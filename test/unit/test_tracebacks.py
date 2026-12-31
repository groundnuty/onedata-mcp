"""A tool's error is logged with a plain traceback, so that refusals do not hold the server up
(M-242)."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock
from rich.traceback import Traceback

from benchmark.k2val.app import build_app
from onedata_mcp.modules import files
from onedata_mcp.tool_call import ToolCalls
from onedata_mcp.tracebacks import plain_tracebacks
from test.unit.k2val.fakefed import FakeFed, Node

ROOT = Path(__file__).resolve().parents[2]
SAYS = (
    "import logging, fastmcp, onedata_mcp.main; "
    "print(fastmcp.settings.enable_rich_tracebacks, "
    "[h.rich_tracebacks for h in logging.getLogger('fastmcp').handlers])"
)


@pytest.mark.parametrize(
    ("set_by_hand", "said"), [(None, "False [False, False]"), ("true", "True [False, True]")]
)
def test_the_server_starts_with_plain_tracebacks_unless_they_were_set(
    set_by_hand: str | None, said: str
) -> None:
    """Imported as `onedata-mcp`, the panel's server under test and `fastmcp run` import it. The
    second of the two handlers is the one for what has a traceback."""
    drop = ("ONEDATA_", "OTEL_", "MCP_", "FASTMCP_")
    env = {k: v for k, v in os.environ.items() if not k.startswith(drop)}
    env |= {
        "ONEDATA_MCP_DOTENV": "0",
        "ONEDATA_ONEPROVIDER_HOST": "https://oneprovider.invalid",
        "ONEDATA_ONEPROVIDER_TOKEN": "dummy-token",
        "FASTMCP_ENV_FILE": os.devnull,
    }
    if set_by_hand is not None:
        env["FASTMCP_ENABLE_RICH_TRACEBACKS"] = set_by_hand
    started = subprocess.run(
        [sys.executable, "-c", SAYS],
        capture_output=True,
        text=True,
        cwd=ROOT,
        env=env,
        timeout=120,
        check=False,
    )
    assert started.returncode == 0, started.stderr
    assert started.stdout.splitlines()[-1] == said


@pytest.fixture
def one_file(monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock) -> None:
    for name in [n for n in os.environ if n.startswith(("ONEDATA_MCP", "MCP_"))]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://local.k2val.datahub.test")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    fed = FakeFed()
    parent = Node(fed.new_id("dir"), "d", fed.add_space("sp"), "DIR")
    file = Node(fed.new_id("file"), "a.txt", parent.fid, "REG", size=2, data=b"1\n")
    fed.nodes |= {parent.fid: parent, file.fid: file}
    httpx_mock.add_callback(fed, is_reusable=True, is_optional=True)


@pytest.mark.asyncio
async def test_ten_refusals_at_once_draw_nothing_and_do_not_wait_for_each_other(
    one_file: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Drawn with their source, ten took 8 s and more; plain, under half a second."""
    drawn: list[object] = []
    monkeypatch.setattr(Traceback, "from_exception", lambda *a, **k: drawn.append(a))
    build_app()  # the panel's in-process server turns them off too
    plain_tracebacks()
    app = FastMCP(name="onedata-mcp-test")
    app.add_middleware(ToolCalls())
    files.register_module(app)
    async with Client(app) as client:

        async def refused() -> bool:
            result = await client.call_tool(
                "create_file", {"path": "/sp/d/a.txt", "content": "2\n"}, raise_on_error=False
            )
            return result.is_error

        assert await refused()  # what is read once is read now
        started = time.perf_counter()
        assert all(await asyncio.gather(*(refused() for _ in range(10))))
        assert time.perf_counter() - started < 5
    assert not drawn
