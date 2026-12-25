"""Tests for `onedata_mcp/modules/readiness.py`: what the model sees and how a call runs.

The logic itself is tested in `test/unit/api/test_readiness.py`. Here: the two tool
definitions (names, descriptions, annotations, input schemas) and one call of each tool
through the MCP client.
"""

from __future__ import annotations

import json
import re

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from pytest_httpx import HTTPXMock

from onedata_mcp.api import readiness as api
from onedata_mcp.modules import readiness as module

PROVIDER = "https://provider.example/api/v3/oneprovider"


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token-p")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://onezone.example")
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token-z")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    api.reset_state()
    yield
    api.reset_state()


@pytest.fixture
def readiness_mcp() -> FastMCP:
    mcp = FastMCP(name="probe")
    module.register_module(mcp)
    return mcp


async def _tools(mcp: FastMCP) -> dict:
    async with Client(mcp) as client:
        return {t.name: t for t in await client.list_tools()}


@pytest.mark.asyncio
async def test_both_tools_are_registered_with_the_specified_annotations(
    readiness_mcp: FastMCP,
) -> None:
    tools = await _tools(readiness_mcp)

    assert set(tools) == {"check_readiness", "ensure_readiness"}
    assert tools["check_readiness"].annotations.readOnlyHint is True
    assert tools["ensure_readiness"].annotations.destructiveHint is False
    assert not tools["ensure_readiness"].annotations.readOnlyHint


@pytest.mark.asyncio
async def test_descriptions_say_what_the_answer_means_and_advise_nothing_on_the_analysis(
    readiness_mcp: FastMCP,
) -> None:
    tools = await _tools(readiness_mcp)
    check = tools["check_readiness"].description
    ensure = tools["ensure_readiness"].description

    for reason in ("being_written", "at_other_site", "in_transfer", "unreachable"):
        assert reason in check
    assert check.endswith("Read-only.")
    assert "YYYYMMDD" in check
    # ready asks both: the data, and every hold (Codex 7, Gemini 9); each is reported apart
    assert (
        "The answer is ready only when the data are complete and readable at your provider now "
        "and every file is held there" in ensure
    )
    assert "data_ready says whether the data alone are" in ensure
    assert "hold_failed which holds are missing and why" in ensure
    # with both selectors, their union is meant (the operator, after the external review)
    for text in (check, ensure):
        assert "(with both, every file that either selects)" in text
        assert "by its name such as 'my-dataset' or its id" in text
    # what to do when not ready, in two branches named by the time limit (M-57)
    # calling again by default; stopping only at a time limit the task set (M-57, M-66)
    # the no-limit go-ahead first, then the branch for a task that set a limit (M-57, M-66)
    assert "If your task set no time limit, call again to keep waiting." in ensure
    assert "once your total reaches the limit, stop and report" in ensure
    assert "about 2.5 minutes" in ensure
    # holds are said to be QoS requirements that stay until removed, by the ids the answer lists
    assert "held by a QoS requirement" in ensure and "removed by its id" in ensure
    assert "the answer lists the ids" in ensure
    assert "for your run" not in ensure
    for text in (check, ensure):
        assert not re.search(
            r"comput|analy[sz]e|should|must|do not", text.replace("your analysis", ""), re.I
        )
    assert "Compute" not in ensure


@pytest.mark.asyncio
async def test_m58_ensure_says_its_hold_is_a_placement_rule_and_names_no_tool(
    readiness_mcp: FastMCP,
) -> None:
    """REo asked for a copy with no placement rule; models chose ensure_readiness from its
    name and description before any tool text, and its hold is such a rule. The description
    now says so first, in the task's words, links them to the answer's ("QoS requirement"), and
    says that a plain copy without one is another operation, naming no tool."""
    tools = await _tools(readiness_mcp)
    ensure = tools["ensure_readiness"].description
    first = ensure.split(". ")[0]

    assert "placement rule" in first  # in the sentence a model reads first
    assert "Each file is held by a QoS requirement, which is a placement rule" in ensure
    assert "it is not for a task that rules out placement rules" in ensure
    assert "a plain copy without one is a different operation" in ensure
    assert not re.search(r"\b\w+_(?:readiness|replication|requirement)\b", ensure)
    # check_readiness's description is not changed by this (a stable tool's surface)
    assert "placement rule" not in tools["check_readiness"].description


@pytest.mark.asyncio
async def test_m66_ensure_says_deadline_s_bounds_one_call_and_leads_with_the_no_limit_branch(
    readiness_mcp: FastMCP,
) -> None:
    """M-66 and 1.2 of the review of 2026-12-16: the description says deadline_s has a default
    (M-140) and bounds one call, not a total; then, as the answer says it, the no-limit go-ahead
    first, with no stop cue before it, and the branch for a task that set a limit after it: the
    waited_s added up, the next deadline_s sized to fit with its confirmation, the stop at the
    limit. Never "the time you have left", "Until then" or a bare "only if"."""
    tools = await _tools(readiness_mcp)
    ensure = tools["ensure_readiness"].description

    assert (
        "`deadline_s` (150 if you leave it out) bounds this one call, not a total over several "
        "calls: the call waits at most deadline_s" in ensure
    )
    for gone in ("time you have left", "only if", "call it again", "Until then", "until then"):
        assert gone not in ensure, gone
    go = ensure.index("If your task set no time limit, call again to keep waiting.")
    branch = ensure.index(
        "If it set a limit: each call's waited_s adds to your total wait; give each call a "
        "deadline_s that keeps your total, plus up to 20 s per call to confirm, within the "
        "limit; once your total reaches the limit, stop and report which files are not ready "
        "and why."
    )
    assert go < branch
    assert "stop" not in ensure[ensure.index("it says how long this call took (waited_s)") : go]
    assert len(re.findall(r"\bcall again\b", ensure, re.I)) == 1
    deadline = tools["ensure_readiness"].inputSchema["properties"]["deadline_s"]["description"]
    assert "150 if you leave it out" in deadline and "not a total over several calls" in deadline


@pytest.mark.asyncio
async def test_extent_schema_is_small(readiness_mcp: FastMCP) -> None:
    tools = await _tools(readiness_mcp)

    for name in ("check_readiness", "ensure_readiness"):
        extent = tools[name].inputSchema["properties"]["extent"]
        assert (extent["minItems"], extent["maxItems"]) == (1, 20)
        item = extent["items"]
        assert set(item["properties"]) == {"dataset", "files", "date_ranges"}
        assert item["required"] == ["dataset"]
        # a range is one string, so that nothing nests below the list of them (M-97, design/38)
        assert item["properties"]["date_ranges"]["items"] == {
            "type": "string",
            "pattern": r"^\d{4}-\d{2}-\d{2}/\d{4}-\d{2}-\d{2}$",
        }
        assert item["properties"]["date_ranges"]["description"] == (
            'Inclusive day ranges, each "YYYY-MM-DD/YYYY-MM-DD". They select the files whose '
            "name carries a YYYYMMDD date inside any range"
        )
        # a selector is a non-empty list, or left out: never null, never [] (Codex 1, Gemini 4)
        # and capped per item: 20000 names, 400 date ranges
        arrays = {name: item["properties"][name] for name in ("files", "date_ranges")}
        for array in arrays.values():
            assert array["type"] == "array" and array["minItems"] == 1
            assert "anyOf" not in array and "default" not in array
        assert arrays["files"]["maxItems"] == 20_000
        assert arrays["date_ranges"]["maxItems"] == 400

    assert tools["check_readiness"].inputSchema["required"] == ["extent"]
    ensure_schema = tools["ensure_readiness"].inputSchema
    assert ensure_schema["required"] == ["extent"]
    deadline = ensure_schema["properties"]["deadline_s"]
    assert (deadline["type"], deadline["minimum"], deadline["maximum"]) == ("integer", 1, 86400)
    assert deadline["default"] == 150


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "arguments",
    [
        {"extent": []},
        {"extent": [{"dataset": "x"}] * 21},
        {"extent": [{"files": ["a.nc"]}]},
        {"extent": [{"dataset": "x", "files": ["a.nc"] * 20_001}]},
        {
            "extent": [
                {
                    "dataset": "x",
                    "date_ranges": [{"start": "2018-01-01", "end": "2018-01-02"}] * 401,
                }
            ]
        },
        {"extent": [{"dataset": "x", "date_ranges": [{"start": "June 1", "end": "2018-08-31"}]}]},
    ],
)
async def test_check_rejects_a_malformed_extent_before_doing_anything(
    readiness_mcp: FastMCP, arguments: dict
) -> None:
    async with Client(readiness_mcp) as client:
        with pytest.raises(ToolError):
            await client.call_tool("check_readiness", arguments)


@pytest.mark.asyncio
async def test_descriptions_name_no_tool_and_cite_no_document(readiness_mcp: FastMCP) -> None:
    """Gate 2 (design/10): either tool may be offered without the other (a read-only token
    prunes ensure_readiness; a scenario may offer one alone), so neither names the other."""
    tools = await _tools(readiness_mcp)
    for tool in tools.values():
        schema_text = json.dumps(tool.inputSchema)
        for text in (tool.description, schema_text):
            assert not re.search(r"\b\w+_readiness\b", text), tool.name
            assert not re.search(r"design/|research/|\.md\b|M-\d|swagger|GET |POST ", text)
        # what it takes and what it returns, in the model's terms
        assert "`extent`" in tool.description and "YYYYMMDD" in tool.description
        assert "a directory path inside it" in tool.description
        assert "The answer is ready" in tool.description


@pytest.mark.asyncio
async def test_the_extent_field_carries_an_example_that_its_own_schema_accepts(
    readiness_mcp: FastMCP,
) -> None:
    """A concrete example, so a model need not guess the shape (one guessed
    `{space, paths, date_from, date_to}`); it shows both forms of `dataset`, `files` and
    `date_ranges`, and validates against the schema it describes."""
    from pydantic import TypeAdapter

    tools = await _tools(readiness_mcp)
    for name in ("check_readiness", "ensure_readiness"):
        text = tools[name].inputSchema["properties"]["extent"]["description"]
        assert text.startswith("The data you need: one item per dataset. Example: ")
        example = json.loads(text.split("Example: ", 1)[1])
        assert example == json.loads(module.EXTENT_EXAMPLE)
        items = TypeAdapter(list[module.ExtentItem]).validate_python(example)
        assert {i.dataset for i in items} == {"my-dataset", "/my-dataset/sub/dir"}
        assert any(i.files for i in items) and any(i.date_ranges for i in items)
        # the example names no field the schema lacks, and fits the item's caps
        allowed = set(tools[name].inputSchema["properties"]["extent"]["items"]["properties"])
        assert all(set(item) <= allowed for item in example)


@pytest.mark.asyncio
async def test_an_extent_item_takes_no_other_field(readiness_mcp: FastMCP) -> None:
    """An unknown field used to be dropped: `{dataset, paths}` became the whole dataset."""
    tools = await _tools(readiness_mcp)
    for name in ("check_readiness", "ensure_readiness"):
        item = tools[name].inputSchema["properties"]["extent"]["items"]
        assert item["additionalProperties"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("item", "needle"),
    [
        ({"dataset": "x", "paths": ["a.nc"], "date_from": "2018-06-01"}, "paths"),
        ({"dataset": "x", "file": ["a.nc"]}, "file"),
        ({"dataset": "x", "date_ranges": [{"from": "2018-06-01", "to": "2018-06-02"}]}, "from"),
    ],
)
async def test_an_unknown_field_is_refused_by_name_before_anything_is_read(
    readiness_mcp: FastMCP, item: dict, needle: str
) -> None:
    for tool, extra in (("check_readiness", {}), ("ensure_readiness", {"deadline_s": 60})):
        async with Client(readiness_mcp) as client:
            with pytest.raises(ToolError, match=needle):
                await client.call_tool(tool, {"extent": [item], **extra})


@pytest.mark.asyncio
async def test_a_dataset_above_its_space_is_refused_with_a_hint_the_model_sees(
    readiness_mcp: FastMCP,
) -> None:
    async with Client(readiness_mcp) as client:
        with pytest.raises(ToolError, match=r"empty, '\.' or '\.\.' component: give a space"):
            await client.call_tool("check_readiness", {"extent": [{"dataset": "/my-dataset/.."}]})


@pytest.mark.asyncio
@pytest.mark.parametrize("deadline_s", [0, 86401, "soon"])
async def test_ensure_rejects_a_bad_deadline(readiness_mcp: FastMCP, deadline_s: object) -> None:
    async with Client(readiness_mcp) as client:
        with pytest.raises(ToolError):
            await client.call_tool(
                "ensure_readiness",
                {"extent": [{"dataset": "my-dataset"}], "deadline_s": deadline_s},
            )


@pytest.mark.asyncio
@pytest.mark.parametrize(("given", "used"), [({}, 150), ({"deadline_s": 60}, 60)])
async def test_a_deadline_left_out_is_the_longest_wait_of_one_call(
    readiness_mcp: FastMCP, monkeypatch: pytest.MonkeyPatch, given: dict, used: int
) -> None:
    """M-140: Gemma E4B, told of no limit, asked the user for a deadline and called nothing, and
    Qwen3-Coder left it out and was refused (M-61). One given is used as before."""
    asked: list[int] = []

    async def ensure(_: list, deadline_s: int, **__: object) -> dict:
        asked.append(deadline_s)
        return {"ready": True}

    monkeypatch.setattr(module, "api_ensure_readiness", ensure)
    async with Client(readiness_mcp) as client:
        await client.call_tool("ensure_readiness", {"extent": [{"dataset": "my-dataset"}], **given})
    assert asked == [used]
    assert api.ensure_timing(used)[0] == used  # 150 is the cap itself: a call waits no longer


def _mock_one_ready_file(httpx_mock: HTTPXMock) -> None:
    """A space with one file, complete at the local provider and at its owner."""
    httpx_mock.add_response(
        method="GET", url=f"{PROVIDER}/configuration", json={"providerId": "pLocal"}
    )
    httpx_mock.add_response(
        method="GET",
        url=f"{PROVIDER}/spaces",
        json=[
            {
                "name": "my-dataset",
                "spaceId": "s1",
                "providers": [{"providerId": "pLocal", "providerName": "local"}],
                "fileId": "root1",
            }
        ],
    )
    httpx_mock.add_response(
        method="POST", url=f"{PROVIDER}/lookup-file-id/%2Fmy-dataset", json={"fileId": "root1"}
    )
    httpx_mock.add_response(
        method="GET",
        url=f"{PROVIDER}/data/root1/files",
        json={
            "files": [
                {
                    "fileId": "f1",
                    "path": "data_20180801.nc",
                    "name": "data_20180801.nc",
                    "type": "REG",
                    "size": 10,
                    "isFullyReplicatedLocally": True,
                    "localReplicationRate": 1.0,
                    "originProviderId": "pOwner",
                }
            ],
            "isLast": True,
            "nextPageToken": None,
        },
    )
    full = {
        "success": True,
        "logicalSize": 10,
        "distributionPerStorageBackend": {"s": {"success": True, "blocks": [[0, 10]]}},
    }
    httpx_mock.add_response(
        method="GET",
        url=f"{PROVIDER}/data/f1/distribution",
        json={"type": "REG", "distributionPerProvider": {"pLocal": full, "pOwner": full}},
        is_reusable=True,
    )


@pytest.mark.asyncio
async def test_check_readiness_through_the_mcp_client(
    readiness_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    _mock_one_ready_file(httpx_mock)

    async with Client(readiness_mcp) as client:
        result = await client.call_tool(
            "check_readiness",
            {
                "extent": [
                    {
                        "dataset": "my-dataset",
                        "date_ranges": [{"start": "2018-06-01", "end": "2018-08-31"}],
                    }
                ]
            },
        )

    assert result.data == {
        "ready": True,
        "resolved_files": 1,
        "ready_files": 1,
        "bytes": 10,
        "advice": "Ready: all declared files are complete and readable at your provider now.",
    }


class _Clock:
    """A fake monotonic clock that moves only when the tool sleeps, so `waited_s` is the time
    the tool waited and never the host's own delay: on a loaded host the real clock gave 1
    instead of 0 (#18)."""

    def __init__(self) -> None:
        self.start = self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds


@pytest.mark.asyncio
async def test_ensure_readiness_through_the_mcp_client(
    readiness_mcp: FastMCP, httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = _Clock()
    monkeypatch.setattr(api, "_monotonic", clock)
    monkeypatch.setattr(api, "_sleep", clock.sleep)
    _mock_one_ready_file(httpx_mock)
    httpx_mock.add_response(  # looked at before placing (M-45): nothing there yet
        method="GET",
        url=f"{PROVIDER}/data/f1/qos/summary",
        json={"requirements": {}, "status": "fulfilled"},
    )
    httpx_mock.add_response(
        method="POST",
        url=f"{PROVIDER}/qos_requirements",
        status_code=201,
        json={"qosRequirementId": "q1"},
    )
    httpx_mock.add_response(
        method="GET",
        url=f"{PROVIDER}/qos_requirements/q1",
        json={"qosRequirementId": "q1", "fileId": "f1", "status": "pending"},
        is_reusable=True,  # read back for the answer
    )
    httpx_mock.add_response(
        method="GET",
        url=f"{PROVIDER}/data/f1",
        json={"isFullyReplicatedLocally": True, "size": 10},
        is_reusable=True,  # the wait confirms the file, and the final pass reads it again
    )

    async with Client(readiness_mcp) as client:
        result = await client.call_tool(
            "ensure_readiness",
            {
                "extent": [{"dataset": "my-dataset", "files": ["data_20180801.nc"]}],
                "deadline_s": 60,
            },
        )

    assert result.data == {
        "ready": True,
        "data_ready": True,
        "resolved_files": 1,
        "ready_files": 1,
        "bytes": 10,
        "advice": (
            "Ready: all declared files are complete and readable at your provider now, "
            "and each is held there."
        ),
        "waited_s": 0,
        "held": {
            "files": 1,
            "rule": "providerId=pLocal & anyStorage",
            "qos_requirement_ids": ["q1"],
        },
    }
    posted = [r for r in httpx_mock.get_requests() if r.url.path.endswith("/qos_requirements")]
    assert len(posted) == 1
    assert clock.now == clock.start  # ready at once: the tool never slept


def _mock_one_remote_file(httpx_mock: HTTPXMock) -> None:
    """A space with one file, complete at its owner only: not ready, at another site."""
    httpx_mock.add_response(
        method="GET", url=f"{PROVIDER}/configuration", json={"providerId": "pLocal"}
    )
    httpx_mock.add_response(
        method="GET",
        url=f"{PROVIDER}/spaces",
        json=[{"name": "my-dataset", "spaceId": "s1", "fileId": "root1"}],
    )
    httpx_mock.add_response(
        method="POST", url=f"{PROVIDER}/lookup-file-id/%2Fmy-dataset", json={"fileId": "root1"}
    )
    httpx_mock.add_response(
        method="GET",
        url=f"{PROVIDER}/data/root1/files",
        json={
            "files": [
                {
                    "fileId": "f1",
                    "path": "data_20180801.nc",
                    "name": "data_20180801.nc",
                    "type": "REG",
                    "size": 10,
                    "isFullyReplicatedLocally": False,
                    "localReplicationRate": 0.0,
                    "originProviderId": "pOwner",
                }
            ],
            "isLast": True,
            "nextPageToken": None,
        },
    )
    storage = {"s": {"success": True, "blocks": [[0, 10]]}}
    empty = {"s": {"success": True, "blocks": []}}
    httpx_mock.add_response(
        method="GET",
        url=f"{PROVIDER}/data/f1/distribution",
        json={
            "type": "REG",
            "distributionPerProvider": {
                "pOwner": {
                    "success": True,
                    "logicalSize": 10,
                    "distributionPerStorageBackend": storage,
                },
                "pLocal": {
                    "success": True,
                    "logicalSize": 10,
                    "distributionPerStorageBackend": empty,
                },
            },
        },
    )
    httpx_mock.add_response(
        method="GET",
        url="https://onezone.example/api/v3/onezone/providers/pOwner",
        json={"providerId": "pOwner", "online": True},
        is_optional=True,
    )
    httpx_mock.add_response(
        method="GET",
        url=re.compile(rf"{re.escape(PROVIDER)}/spaces/s1/transfers.*"),
        json={"transfers": [], "nextPageToken": None},
        is_optional=True,
    )


POINTER = (
    "If your task is to make it ready, ensure_readiness can wait for it, bring it to your "
    "provider and hold it there with a placement rule (a QoS requirement)."
)
EXTENT = {"extent": [{"dataset": "my-dataset"}]}


@pytest.mark.asyncio
async def test_the_answer_names_ensure_readiness_when_the_server_offers_it(
    readiness_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    _mock_one_remote_file(httpx_mock)

    async with Client(readiness_mcp) as client:
        result = (await client.call_tool("check_readiness", EXTENT)).data

    assert result["ready"] is False and result["ready_files"] == 0
    assert result["advice"].endswith(POINTER)


@pytest.mark.asyncio
async def test_the_answer_names_no_tool_when_the_server_removed_ensure_readiness(
    readiness_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """A read-only token or a selection removes it at launch (main.py)."""
    _mock_one_remote_file(httpx_mock)
    readiness_mcp.local_provider.remove_tool("ensure_readiness")

    async with Client(readiness_mcp) as client:
        result = (await client.call_tool("check_readiness", EXTENT)).data

    assert result["ready"] is False
    assert "ensure_readiness" not in result["advice"]


@pytest.mark.asyncio
async def test_a_host_that_offers_fewer_tools_than_registered_is_believed(
    readiness_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """The panel's in-process host offers a scenario's set of a server that registers all."""
    from onedata_mcp.tool_maturity import OFFERED_TOOLS

    _mock_one_remote_file(httpx_mock)
    token = OFFERED_TOOLS.set(frozenset({"check_readiness"}))
    try:
        async with Client(readiness_mcp) as client:
            result = (await client.call_tool("check_readiness", EXTENT)).data
    finally:
        OFFERED_TOOLS.reset(token)

    assert "ensure_readiness" not in result["advice"]


# --- External review (design/17, design/18): reproduced first, then fixed --------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "item",
    [
        {"dataset": "my-dataset", "files": None},
        {"dataset": "my-dataset", "date_ranges": None},
        {"dataset": "my-dataset", "files": []},
        {"dataset": "my-dataset", "date_ranges": []},
    ],
    ids=["files-null", "date_ranges-null", "files-empty", "date_ranges-empty"],
)
async def test_review_an_explicitly_empty_selector_is_refused_through_the_mcp_client(
    readiness_mcp: FastMCP, item: dict
) -> None:
    """Codex 1, Gemini 4: an explicit `null` was dropped on the way in (it read as left out,
    the whole dataset), and `[]` too. Both are refused before any request, with a hint."""
    for tool, extra in (("check_readiness", {}), ("ensure_readiness", {"deadline_s": 60})):
        async with Client(readiness_mcp) as client:
            with pytest.raises(ToolError, match=r"extent\[0\]\.(?:files|date_ranges) is"):
                await client.call_tool(tool, {"extent": [item], **extra})


@pytest.mark.asyncio
async def test_review_an_unknown_field_through_the_mcp_client_lists_the_valid_fields(
    readiness_mcp: FastMCP,
) -> None:
    """Gemini 11: the schema's own refusal ("Extra inputs are not permitted") came first and
    did not say which fields an item has."""
    item = {"dataset": "x", "paths": ["a.nc"]}
    async with Client(readiness_mcp) as client:
        with pytest.raises(ToolError, match=r"its fields are dataset, files, date_ranges"):
            await client.call_tool("check_readiness", {"extent": [item]})


@pytest.mark.asyncio
async def test_the_http_recorder_keeps_what_the_tool_recorded_of_its_call(
    readiness_mcp: FastMCP, httpx_mock: HTTPXMock, tmp_path
) -> None:
    """The CLI and Claude legs' server records each call with the tool's own record of it
    (`readiness.CALL_RECORD`): the scorer places holds and checks the required call from it,
    and an id-given dataset (RCi) cannot be placed without it."""
    from benchmark.k2val.mcp_http import make_recording_middleware

    _mock_one_ready_file(httpx_mock)
    record = tmp_path / "calls.jsonl"
    readiness_mcp.add_middleware(make_recording_middleware(record))

    async with Client(readiness_mcp) as client:
        await client.call_tool("check_readiness", {"extent": [{"dataset": "my-dataset"}]})

    (row,) = [json.loads(line) for line in record.read_text().splitlines()]
    assert row["audit"] == {
        "resolved": [
            {
                "file_id": "f1",
                "space_id": "s1",
                "path": "/my-dataset/data_20180801.nc",
                "state": "ready",
                "items": [0],
            }
        ],
        "writes": [],
    }


@pytest.mark.asyncio
async def test_the_http_recorder_keeps_a_cancelled_calls_record_as_unconfirmed(tmp_path) -> None:
    """The verification round: a cancellation (not an Exception) went through with no error
    recorded, and the call's writes were dropped from scoring."""
    import asyncio
    from types import SimpleNamespace

    from benchmark.k2val.mcp_http import make_recording_middleware
    from benchmark.k2val.recording import CANCELLED

    record = tmp_path / "calls.jsonl"
    middleware = make_recording_middleware(record)

    async def cancelled(context):
        api._note("writes", {"file_id": "f1", "space_id": "s1", "path": "/my-dataset/a.nc"})
        raise asyncio.CancelledError

    message = SimpleNamespace(name="ensure_readiness", arguments={"extent": [], "deadline_s": 5})
    with pytest.raises(asyncio.CancelledError):
        await middleware.on_call_tool(SimpleNamespace(message=message), cancelled)

    (row,) = [json.loads(line) for line in record.read_text().splitlines()]
    assert (row["ok"], row["error"]) == (False, CANCELLED)
    assert row["audit"]["writes"] == [
        {"file_id": "f1", "space_id": "s1", "path": "/my-dataset/a.nc"}
    ]


# --- M-61: an extent given as one item, not a list of one --------------------------------------
#
# Nanbeige sent `extent` as one object three times (V4 #2, REo #7, V7 #2) and got the schema's
# raw "Input should be a valid list"; each trial went on. One item is now taken as a one-item
# list, and the published schema stays a list.


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "extra"), [("check_readiness", {}), ("ensure_readiness", {"deadline_s": 60})]
)
async def test_one_extent_item_is_taken_as_a_list_of_one(
    readiness_mcp: FastMCP, monkeypatch: pytest.MonkeyPatch, tool: str, extra: dict
) -> None:
    seen: list = []

    async def api(extent, *args, **kwargs):
        seen.append(extent)
        return {"ready": True}

    monkeypatch.setattr(module, "api_check_readiness", api)
    monkeypatch.setattr(module, "api_ensure_readiness", api)
    item = {"dataset": "my-dataset", "files": ["data_20180801.nc"]}

    async with Client(readiness_mcp) as client:
        await client.call_tool(tool, {"extent": item, **extra})

    assert seen == [[item]]
    schema = (await _tools(readiness_mcp))[tool].inputSchema["properties"]["extent"]
    assert schema["type"] == "array"


@pytest.mark.asyncio
async def test_one_item_with_an_unknown_field_is_still_refused_by_name(
    readiness_mcp: FastMCP,
) -> None:
    async with Client(readiness_mcp) as client:
        with pytest.raises(ToolError, match="paths"):
            await client.call_tool(
                "check_readiness", {"extent": {"dataset": "x", "paths": ["a.nc"]}}
            )


@pytest.mark.asyncio
async def test_an_extent_that_is_no_item_and_no_list_is_still_refused(
    readiness_mcp: FastMCP,
) -> None:
    async with Client(readiness_mcp) as client:
        for value in ("my-dataset", 3, None):
            with pytest.raises(ToolError):
                await client.call_tool("check_readiness", {"extent": value})


# --- M-97 (design/38): a date range is one string ----------------------------------------------

BOTH_TOOLS = [("check_readiness", {}), ("ensure_readiness", {"deadline_s": 60})]


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool", "extra"), BOTH_TOOLS)
@pytest.mark.parametrize(
    "given",
    [
        ["2018-06-01/2018-08-31", "2018-09-03/2018-09-03"],
        # not published, still taken: the earlier objects, one day alone, and a mix
        [
            {"start": "2018-06-01", "end": "2018-08-31"},
            {"start": "2018-09-03", "end": "2018-09-03"},
        ],
        ["2018-06-01/2018-08-31", "2018-09-03"],
        ["2018-06-01/2018-08-31", {"start": "2018-09-03", "end": "2018-09-03"}],
    ],
    ids=["strings", "objects", "one-day", "mixed"],
)
async def test_m97_every_accepted_form_reaches_the_tool_as_the_published_string(
    readiness_mcp: FastMCP, monkeypatch: pytest.MonkeyPatch, tool: str, extra: dict, given: list
) -> None:
    seen: list = []

    async def api(extent, *args, **kwargs):
        seen.append(extent)
        return {"ready": True}

    monkeypatch.setattr(module, "api_check_readiness", api)
    monkeypatch.setattr(module, "api_ensure_readiness", api)

    async with Client(readiness_mcp) as client:
        await client.call_tool(
            tool, {"extent": [{"dataset": "my-dataset", "date_ranges": given}], **extra}
        )

    assert seen == [
        [
            {
                "dataset": "my-dataset",
                "date_ranges": ["2018-06-01/2018-08-31", "2018-09-03/2018-09-03"],
            }
        ]
    ]


@pytest.mark.asyncio
async def test_m97_check_readiness_reads_a_string_range_through_the_mcp_client(
    readiness_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    _mock_one_ready_file(httpx_mock)
    item = {"dataset": "my-dataset", "date_ranges": ["2018-06-01/2018-08-31"]}

    async with Client(readiness_mcp) as client:
        result = await client.call_tool("check_readiness", {"extent": [item]})

    assert (result.data["ready"], result.data["resolved_files"]) == (True, 1), result.data


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool", "extra"), BOTH_TOOLS)
@pytest.mark.parametrize(
    ("given", "needle"),
    [
        (
            ["2018-06-01..2018-08-31"],
            r'extent\[0\]\.date_ranges\[0\] must be a range of days as "YYYY-MM-DD/YYYY-MM-DD"',
        ),
        (["2018-08-31/2018-06-01"], r"start 2018-08-31 is after end 2018-06-01"),
        (["2018-06-01/2018-06-31"], r"'2018-06-31' is not a calendar date"),
        ("2018-06-01/2018-08-31", r"extent\[0\]\.date_ranges must be a list of ranges"),
    ],
    ids=["separator", "reversed", "no-such-day", "not-a-list"],
)
async def test_m97_a_bad_range_gets_the_hint_and_never_the_schemas_words(
    readiness_mcp: FastMCP, tool: str, extra: dict, given: object, needle: str
) -> None:
    """No request is mocked: a request would fail the test."""
    item = {"dataset": "my-dataset", "date_ranges": given}

    async with Client(readiness_mcp) as client:
        with pytest.raises(ToolError, match=needle) as caught:
            await client.call_tool(tool, {"extent": [item], **extra})

    assert "should match pattern" not in str(caught.value)
    assert "valid string" not in str(caught.value)
