"""For the tests of design/69: the k2val fake federation with 25.0's whole file ids, a recursive
listing that comes in pages, requests that can be refused, and a clock for the holds. The calls go
through the MCP layer of the whole server, one session to a `Client`."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from benchmark.k2val.app import build_app
from onedata_mcp.api import files, lost_writes, qos, readiness, transfers, trash
from test.unit.k2val.fakefed import LOCAL_HOST, LOCAL_ID, ZONE_HOST, FakeFed, Node, error
from test.unit.k2val.whole_ids import SPACE, whole_id_of
from test.unit.named import unnamed

Refusal = Callable[[httpx.Request], bool]


class Fed(FakeFed):
    """One space, `sp`, that both sites support."""

    def __init__(self) -> None:
        super().__init__()
        self.space_ids = {"sp": SPACE}
        self.refused: list[tuple[Refusal, httpx.Response]] = []
        self.add_space("sp")

    def new_id(self, prefix: str) -> str:
        made = super().new_id(prefix)
        return whole_id_of(made) if prefix in ("root", "dir", "file") else made

    def folder(self, path: str) -> Node:
        """The directory at `path`, made with its parents."""
        node = self.find(path)
        if node is None:
            parent, name = path.rsplit("/", 1)
            node = Node(self.new_id("dir"), name, self.folder(parent).fid, "DIR")
            self.nodes[node.fid] = node
        return node

    def file(self, path: str, data: bytes = b"data", *, meta: Any = None) -> Node:
        parent, name = path.rsplit("/", 1)
        node = Node(
            self.new_id("file"),
            name,
            self.folder(parent).fid,
            "REG",
            len(data),
            {LOCAL_ID: [[0, len(data)]]},
            data=data,
            meta=meta,
        )
        self.nodes[node.fid] = node
        return node

    def files_at(self, path: str) -> list[str]:
        """The files under a directory, relative to it."""
        under = path.rstrip("/") + "/"
        every = (self.path_of(n) for n in self.nodes.values() if n.kind == "REG")
        return sorted(p.removeprefix(under) for p in every if p.startswith(under))

    def trashed(self) -> list[str]:
        """The files in the trash, without the directory of each deletion."""
        return sorted(p.split("/", 1)[1] for p in self.files_at(f"/sp/{trash.TRASH}"))

    def removals(self) -> list[str]:
        """What was deleted for good."""
        return [path for method, _, path in self.requests if method == "DELETE"]

    def moves(self) -> int:
        """The moves of a user's things; not the one that names a new folder of the trash."""
        return sum(
            m == "PUT"
            and p.startswith("/cdmi/")
            and trash._ENTRY.fullmatch(p.rstrip("/").rsplit("/", 1)[1]) is None
            for m, _, p in self.requests
        )

    def refuse(self, when: Refusal, answer: httpx.Response | None = None) -> None:
        self.refused.append((when, answer or error(403, "eacces")))

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        for when, answer in self.refused:
            if when(request):
                return answer
        return await super().__call__(request)

    def _files(self, fid: str, body: dict) -> httpx.Response:
        answer = super()._files(fid, body)
        if answer.status_code != 200:
            return answer
        page = json.loads(answer.content)
        start = int(body.get("token") or 0)
        end = start + int(body.get("limit") or 1000)
        page["nextPageToken"] = str(end) if end < len(page["files"]) else None
        page["files"] = page["files"][start:end]
        return httpx.Response(200, json=page)


def making_the_trash(request: httpx.Request) -> bool:
    return request.method == "PUT" and f"/path/{trash.TRASH}/" in request.url.path


@pytest.fixture
def fed(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> Fed:
    for name in (
        "ONEDATA_ONEZONE_TOKEN",
        "ONEDATA_MCP_SMALL_MODEL_GATES",
        trash.KEEP_ENV,
        files.COPY_MAX_ENV,
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(trash.LEVEL_ENV, _level(request))
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", LOCAL_HOST)
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", ZONE_HOST)
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    monkeypatch.setenv(qos.STATUS_WAIT_ENV, "0")
    monkeypatch.setenv(transfers.REPORT_WAIT_ENV, "0")
    monkeypatch.setattr(lost_writes, "SETTLE_S", 0)
    monkeypatch.setattr(files, "COPY_SETTLE_S", 0)
    fake = Fed()
    httpx_mock.add_callback(fake, is_reusable=True, is_optional=True)
    readiness.reset_state()
    return fake


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The time by which refusals hold, moved by hand."""
    now = [time.monotonic()]
    monkeypatch.setattr(files, "_monotonic", lambda: now[0])
    return now


def _level(request: pytest.FixtureRequest) -> str:
    """The level of delete protection that a module of tests is for: its `LEVEL`."""
    return getattr(request.module, "LEVEL", trash.TRASH_ONLY)


def app_at(level: str, keep: str | None = None) -> FastMCP:
    """The server as it is registered under these settings."""
    with pytest.MonkeyPatch.context() as env:
        env.setenv(trash.LEVEL_ENV, level)
        if keep is None:
            env.delenv(trash.KEEP_ENV, raising=False)
        else:
            env.setenv(trash.KEEP_ENV, keep)
        return build_app()


@pytest.fixture(scope="module")
def app(request: pytest.FixtureRequest) -> FastMCP:
    return app_at(_level(request))


async def call(client: Client, tool: str, **arguments: Any) -> tuple[bool, Any]:
    """(whether the call failed, what the model reads)."""
    result = await client.call_tool(tool, arguments, raise_on_error=False)
    text = "\n".join(c.text for c in result.content).removeprefix(f"Error calling tool '{tool}': ")
    if result.is_error:
        return True, unnamed(text, arguments)
    try:
        return False, json.loads(text)
    except ValueError:
        return False, text


async def done(client: Client, tool: str, **arguments: Any) -> Any:
    failed, answer = await call(client, tool, **arguments)
    assert not failed, answer
    return answer


async def refused(client: Client, tool: str, **arguments: Any) -> str:
    failed, answer = await call(client, tool, **arguments)
    assert failed, answer
    return answer


def shown_call(note: str, tool: str) -> dict[str, str]:
    """The inputs of the call of `tool` that a note shows."""
    pattern = re.compile(r'(?:, )?(\w+)=("(?:[^"\\]|\\.)*")')
    at, inputs = note.index(f"{tool}(") + len(tool) + 1, {}
    while found := pattern.match(note, at):
        inputs[found[1]], at = json.loads(found[2]), found.end()
    assert note[at] == ")", note
    return inputs
