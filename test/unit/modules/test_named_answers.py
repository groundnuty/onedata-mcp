"""An answer about one file begins with `file` (M-243, after M-239).

A model that asks about many files in one round has only the order of the answers to go by. The
answer names the path the caller gave, or the id where it gave one; no request is added. A file's
own metadata may hold a key `file`: it stays where it was, under its type.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from typing import Any

import pytest
import pytest_asyncio
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.modules import files, qos
from onedata_mcp.tool_call import ToolCalls
from test.unit.k2val.fakefed import FakeFed, Node
from test.unit.object_ids import file_id

FILE = "/sp/d/data_1.bin"
FID = file_id("a" * 32, "space")
OWN = {"file": "other.csv", "level": 18.5}


class Fed(FakeFed):
    def __init__(self) -> None:
        super().__init__()
        self.list_spaces = True
        parent = Node(self.new_id("dir"), "d", self.add_space("sp"), "DIR")
        file = Node(FID, "data_1.bin", parent.fid, "REG", meta=dict(OWN))
        self.nodes |= {parent.fid: parent, file.fid: file}


@pytest.fixture
def fed(monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock) -> Fed:
    for name in [n for n in os.environ if n.startswith(("ONEDATA_MCP", "MCP_"))]:
        monkeypatch.delenv(name)
    for service in ("ONEPROVIDER", "ONEZONE"):
        monkeypatch.setenv(f"ONEDATA_{service}_HOST", "https://local.k2val.datahub.test")
        monkeypatch.setenv(f"ONEDATA_{service}_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    fed = Fed()
    httpx_mock.add_callback(fed, is_reusable=True, is_optional=True)
    return fed


@pytest_asyncio.fixture
async def client(fed: Fed) -> AsyncIterator[Client]:
    app = FastMCP(name="onedata-mcp-test")
    app.add_middleware(ToolCalls())
    for module in (files, qos):
        module.register_module(app)
    async with Client(app) as client:
        yield client


async def _answer(client: Client, tool: str, **arguments: Any) -> dict[str, Any]:
    result = await client.call_tool(tool, arguments)
    assert not result.is_error
    return result.structured_content


ABOUT_ONE_FILE = [
    ("get_file_metadata", {}),
    ("get_file_qos_summary", {}),
    ("get_file_metadata", {"metadata_types": ["xattrs"]}),
]


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool", "more"), ABOUT_ONE_FILE)
async def test_the_answer_begins_with_the_path(client: Client, tool: str, more: dict) -> None:
    answer = await _answer(client, tool, file_id_or_path=FILE, **more)
    assert next(iter(answer)) == "file" and answer["file"] == FILE


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool", "more"), ABOUT_ONE_FILE[:2])
async def test_asked_by_id_the_answer_has_the_id(client: Client, tool: str, more: dict) -> None:
    answer = await _answer(client, tool, file_id_or_path=FID, **more)
    assert next(iter(answer)) == "file" and answer["file"] == FID


@pytest.mark.asyncio
async def test_a_key_file_of_the_file_s_own_stays_under_its_type(client: Client) -> None:
    answer = await _answer(client, "get_file_metadata", file_id_or_path=FILE)
    assert answer["file"] == FILE and answer["json"] == OWN
    assert list(answer) == ["file", "json", "rdf", "xattrs"]
