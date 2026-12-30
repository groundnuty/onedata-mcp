"""The hints that every tool publishes (MCP tool annotations; `onedata_mcp/tool_hints.py`,
design/54, section 2): each tool's own, as a client receives them. Clients act on them: they ask
before a call, run reads side by side, or repeat a call whose answer was lost."""

from __future__ import annotations

from collections.abc import Mapping

import pytest
from fastmcp import Client

from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED

READS = {"readOnlyHint": True, "openWorldHint": False}
# Only adds: another call with the same inputs changes nothing more, or adds once more
ADDS_ONCE = {"destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
ADDS_AGAIN = {"destructiveHint": False, "idempotentHint": False, "openWorldHint": False}
# Replaces or removes something, and the same call again changes nothing more; or it might
REPLACES_OR_REMOVES = {"destructiveHint": True, "idempotentHint": True, "openWorldHint": False}
MOVES = {"destructiveHint": True, "idempotentHint": False, "openWorldHint": False}

WRITES: Mapping[str, dict[str, bool]] = {
    "create_file": ADDS_ONCE,
    "create_directory": ADDS_ONCE,
    "copy_file": REPLACES_OR_REMOVES,  # on the user's words (design/69)
    "ensure_readiness": ADDS_ONCE,
    "add_file_qos_requirement": ADDS_AGAIN,
    "schedule_file_replication": ADDS_AGAIN,
    "set_file_metadata": REPLACES_OR_REMOVES,
    "set_file_xattrs": REPLACES_OR_REMOVES,
    "delete_file": REPLACES_OR_REMOVES,
    "remove_qos_requirement": REPLACES_OR_REMOVES,
    "free_storage_at_site": REPLACES_OR_REMOVES,
    "move_file": MOVES,
}


async def _published(monkeypatch: pytest.MonkeyPatch) -> dict[str, dict[str, bool] | None]:
    """Each tool's hints as a client receives them, the preview tools included."""
    for name in ("ONEDATA_MCP_TOOLS", "ONEDATA_MCP_MATURITY", "ONEDATA_MCP_SMALL_MODEL_GATES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ONEDATA_MCP_EXPERIMENTAL", "1")
    monkeypatch.setattr("onedata_mcp.main.resolve_register_write_tools_sync", lambda: True)
    from onedata_mcp import main

    async with Client(main._create_onedata_mcp_server()) as client:
        return {
            tool.name: tool.annotations and tool.annotations.model_dump(exclude_none=True)
            for tool in await client.list_tools()
        }


@pytest.mark.asyncio
@pytest.mark.parametrize("level", ["off", "trash", "trash_only"])
async def test_every_tool_publishes_its_hints(monkeypatch: pytest.MonkeyPatch, level: str) -> None:
    """A tool that is not among WRITES only reads, and says so: one without hints would be taken
    for one that writes and destroys (`list_user_spaces` was, M-162)."""
    monkeypatch.setenv("ONEDATA_MCP_DELETE_PROTECTION", level)
    # without a trash copy_file replaces nothing (design/69)
    writes = {**WRITES, "copy_file": ADDS_ONCE} if level == "off" else WRITES
    published = await _published(monkeypatch)
    assert published.keys() == ALL_KNOWN | FLAG_GATED
    assert published == {name: writes.get(name, READS) for name in published}
