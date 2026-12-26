"""Inputs that are not as published but mean something clear (`onedata_mcp/inputs.py`, design/43):
a wrong input name, answered for every tool in one place (M-133), and a page token given as the
text `null` (M-134). The published schemas do not change: `test/unit/k2val` holds their hashes."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest
from fastmcp import Client, FastMCP
from pydantic import BaseModel, ConfigDict
from pytest_httpx import HTTPXMock

import onedata_mcp
from benchmark.k2val.app import build_app
from onedata_mcp.inputs import InputNames
from onedata_mcp.modules import files, transfers
from test.unit.object_ids import object_id

SPACE_ID = "9JO5__9nL1b01YEvwnft1r20gwgwlkIp19ND_n8hgxs"
DIR = object_id(f"guid#0cb444f249735948f20eaf93a2dfe54bch3e33#{SPACE_ID}".encode())
PATH = "/omcp-granite/logs-kkmfcdehbmae"
LISTING = "Its inputs are: parent_id_or_path, attributes, limit, offset, token, only."


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


async def _refusal(tool: str, arguments: dict) -> str:
    async with Client(build_app()) as client:
        result = await client.call_tool(tool, arguments, raise_on_error=False)
    assert result.is_error
    return result.content[0].text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "arguments", "answer"),
    [
        # as Granite, LFM3, DeepSeek and Gemini sent them
        (
            "list_children",
            {"parent_path": PATH},
            f"list_children has no input parent_path. {LISTING} The closest is parent_id_or_path. "
            f'Corrected, the call is: parent_id_or_path="{PATH}".',
        ),
        (
            "add_file_qos_requirement",
            {"file_id_or_path": PATH, "expression": "geo=EU", "replicates_num": "2"},
            "add_file_qos_requirement has no input replicates_num. Its inputs are: "
            "file_id_or_path, expression, replicas_num. The closest is replicas_num. Corrected, "
            f'the call is: file_id_or_path="{PATH}", expression="geo=EU", replicas_num=2.',
        ),
        (
            "list_space_transfers",
            {"space_id": "omcp", "file_id_or_path": PATH},
            "list_space_transfers has no input file_id_or_path. Its inputs are: space_id, state, "
            "limit, page_token, file. The closest is file. Corrected, the call is: "
            f'space_id="omcp", file="{PATH}".',
        ),
        (
            "get_file_qos_summary",
            {"path": PATH},
            "get_file_qos_summary has no input path. Its inputs are: file_id_or_path. The closest "
            f'is file_id_or_path. Corrected, the call is: file_id_or_path="{PATH}".',
        ),
        # a tool that takes its inputs by keyword only, one of them with a default (M-140)
        (
            "ensure_readiness",
            {"extents": [{"dataset": "omcp"}]},
            "ensure_readiness has no input extents. Its inputs are: deadline_s, extent. The "
            'closest is extent. Corrected, the call is: extent=[{"dataset": "omcp"}].',
        ),
        (
            "ensure_readiness",
            {"datasets": ["omcp"]},
            "ensure_readiness has no input datasets. Its inputs are: deadline_s, extent. The call "
            "lacks extent.",
        ),
        # the input it stands for is in the call already: none is named
        (
            "list_space_transfers",
            {"space_id": "omcp", "file_id_or_path": PATH, "file": PATH},
            "list_space_transfers has no input file_id_or_path. Its inputs are: space_id, state, "
            "limit, page_token, file.",
        ),
        # no input like it
        (
            "list_children",
            {"parent_id_or_path": PATH, "recursive": True},
            f"list_children has no input recursive. {LISTING}",
        ),
        (
            "list_user_spaces",
            {"limit": 5},
            "list_user_spaces takes no input: call it without limit.",
        ),
        # two wrong names: neither is paired, and what the call lacks is said
        (
            "move_file",
            {"source": PATH, "destination": PATH},
            "move_file has no input source or destination. Its inputs are: src_path, dst_path. The "
            "call lacks src_path, dst_path.",
        ),
        # one input left that it can be, and two: none is chosen
        (
            "move_file",
            {"path": PATH, "dst_path": PATH},
            "move_file has no input path. Its inputs are: src_path, dst_path. The closest is "
            f'src_path. Corrected, the call is: src_path="{PATH}", dst_path="{PATH}".',
        ),
        (
            "move_file",
            {"path": PATH},
            "move_file has no input path. Its inputs are: src_path, dst_path. The call lacks "
            "src_path, dst_path.",
        ),
        # the value would not do there, or something else is wrong: named, and no call shown
        (
            "list_children",
            {"parent_id_or_path": PATH, "files_only": True},
            f"list_children has no input files_only. {LISTING} The closest is only.",
        ),
        (
            "list_children",
            {"parent_path": PATH, "limit": 999},
            f"list_children has no input parent_path. {LISTING} limit: Input should be less than "
            "or equal to 100. The closest is parent_id_or_path.",
        ),
    ],
)
async def test_a_wrong_input_name_is_answered_with_the_tools_inputs(
    tool: str, arguments: dict, answer: str
) -> None:
    assert await _refusal(tool, arguments) == answer


@pytest.mark.asyncio
async def test_a_long_call_is_not_repeated() -> None:
    text = await _refusal("create_file", {"file_path": PATH, "content": "x" * 5000})
    assert text.endswith("The closest is path.") and "xxx" not in text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "arguments", "holds"),
    [
        ("list_children", {}, "parent_id_or_path is missing."),
        (
            "list_children",
            {"parent_id_or_path": PATH, "limit": 0},
            "limit must be greater than or equal to 1; got 0.",
        ),
        ("get_file_attributes", {"file_id_or_path": PATH, "attributes": "[1]"}, "attributes must"),
    ],
)
async def test_any_other_wrong_input_is_named_too(tool: str, arguments: dict, holds: str) -> None:
    text = await _refusal(tool, arguments)
    assert text.startswith(holds) and "validation error" not in text


@pytest.mark.asyncio
async def test_a_validation_error_inside_a_tool_is_not_taken_for_a_wrong_name() -> None:
    class Body(BaseModel):
        model_config = ConfigDict(extra="forbid")

    app = FastMCP(name="t")
    app.add_middleware(InputNames())

    @app.tool
    async def reads(path: str) -> str:
        return str(Body.model_validate({path: 1}))

    async with Client(app) as client:
        result = await client.call_tool("reads", {"path": "x"}, raise_on_error=False)
    assert "Extra inputs are not permitted" in result.content[0].text


def test_the_server_and_the_panels_app_both_answer_so() -> None:
    main = (Path(onedata_mcp.__file__).parent / "main.py").read_text(encoding="utf-8")
    added = [
        node.args[0].func.id
        for node in ast.walk(ast.parse(main))
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "add_middleware"
    ]
    assert "InputNames" in added
    assert any(isinstance(m, InputNames) for m in build_app().middleware)


# --- the page token given as text (M-134) -------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("token", ["null", "None", "NULL", "", " null "])
@pytest.mark.parametrize("tool", ["list_children", "list_files_recursively"])
async def test_a_token_that_says_none_starts_the_listing(
    httpx_mock: HTTPXMock, tool: str, token: str
) -> None:
    httpx_mock.add_response(method="GET", json={"children": [], "files": [], "isLast": True})
    app = FastMCP(name="t")
    files.register_module(app)
    async with Client(app) as client:
        await client.call_tool(tool, {"parent_id_or_path": DIR, "token": token})
    (listing,) = httpx_mock.get_requests()
    assert "token" not in json.loads(listing.content or b"{}")


@pytest.mark.asyncio
@pytest.mark.parametrize(("token", "sent"), [("None", None), ("82020310534de6a4", True)])
async def test_the_transfer_listings_token_too(
    monkeypatch: pytest.MonkeyPatch, token: str, sent: bool | None
) -> None:
    seen: list[str | None] = []

    async def listing(_space: str, *, page_token: str | None, **_: object) -> dict:
        seen.append(page_token)
        return {"transfers": ["t"]}

    async def resolved(space: str) -> tuple[str, None]:
        return space, None

    monkeypatch.setattr(transfers, "list_space_transfers", listing)
    monkeypatch.setattr(transfers, "resolve_space_argument", resolved)
    app = FastMCP(name="t")
    transfers.register_module(app)
    async with Client(app) as client:
        await client.call_tool("list_space_transfers", {"space_id": "s", "page_token": token})
    assert seen == [token if sent else None]
