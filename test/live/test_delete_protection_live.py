"""Live test of the levels of delete protection (design/69) against the LOCAL Compose federation.

Skipped unless ONEDATA_MCP_LIVE_PROTECTION=1; with it set, the test refuses any host but a local one
(test/live/local_federation.py).

    make test-protection-live      the usual ONEDATA_* variables, set by hand
    make valfed-protection-live    against the project's own federation, in its space omcp-live

Environment (the usual four, plus ONEDATA_MCP_LIVE_PROTECTION_SPACE, a space the local provider
supports).

Everything it deletes is made under one probe directory. The trash is the space's own: at the end
the test removes, by id, the folders of it whose record names the probe directory and those it made
by hand, and `.mcp-trash` itself only when the test made it and it is empty. Emptying, which the
test brings about, removes from that trash what its rules allow, as any server with a trash would.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import socket
import time
from datetime import UTC, datetime

import pytest
from fastmcp import Client, FastMCP

from onedata_mcp.api import files, trash
from onedata_mcp.inputs import InputNames
from onedata_mcp.modules import files as files_module
from test.live.local_federation import enforce_local_federation

ENABLE = "ONEDATA_MCP_LIVE_PROTECTION"
SPACE_ENV = "ONEDATA_MCP_LIVE_PROTECTION_SPACE"
WHAT = "the live delete-protection test writes and deletes files and directories"
ENTRY = re.compile(r"(\d{8}-\d{6}|never)--(\d{8}-\d{6})--[0-9a-f]{8}")

pytestmark = pytest.mark.skipif(
    os.environ.get(ENABLE) != "1", reason=f"live test: set {ENABLE}=1 (local Compose only)"
)


@pytest.fixture(autouse=True)
def _local_federation_only(monkeypatch: pytest.MonkeyPatch) -> None:
    urls = {"ONEDATA_ONEPROVIDER_HOST": os.environ.get("ONEDATA_ONEPROVIDER_HOST", "")}
    if os.environ.get("ONEDATA_ONEZONE_HOST"):
        urls["ONEDATA_ONEZONE_HOST"] = os.environ["ONEDATA_ONEZONE_HOST"]
    enforce_local_federation(monkeypatch, urls, socket.getaddrinfo, what=WHAT)


def server(level: str, keep: str | None = None) -> FastMCP:
    with pytest.MonkeyPatch.context() as env:
        env.setenv(trash.LEVEL_ENV, level)
        env.delenv(trash.KEEP_ENV, raising=False) if keep is None else env.setenv(
            trash.KEEP_ENV, keep
        )
        mcp = FastMCP(name="onedata-mcp-live-protection")
        mcp.add_middleware(InputNames())
        files_module.register_module(mcp)
        return mcp


async def call(mcp: FastMCP, tool: str, **arguments: object) -> tuple[bool, str]:
    async with Client(mcp) as client:
        result = await client.call_tool(tool, arguments, raise_on_error=False)
    text = "\n".join(c.text for c in result.content)
    print(f"  {tool}({arguments}) -> {'ERROR ' if result.is_error else ''}{text[:400]}")
    return result.is_error, text


async def done(mcp: FastMCP, tool: str, **arguments: object) -> dict:
    failed, text = await call(mcp, tool, **arguments)
    assert not failed, text
    return json.loads(text)


async def refused(mcp: FastMCP, tool: str, **arguments: object) -> str:
    failed, text = await call(mcp, tool, **arguments)
    assert failed, text
    return text


async def there(path: str) -> dict | None:
    return await files._entry_at(path)


async def id_of(path: str) -> str:
    return (await files.get_file_attributes(path, attributes=("fileId",)))["fileId"]


async def now_of_onedata(probe: str) -> float:
    made = await files.create_directory(f"{probe}/clock-{secrets.token_hex(3)}")
    times = await files.get_file_attributes(made["fileId"], attributes=("mtime", "ctime"))
    return float(max(times["mtime"], times["ctime"]))


def stamp(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, UTC).strftime("%Y%m%d-%H%M%S")


def lies_at(answer: dict) -> str:
    return json.loads(re.search(r'src_path=("(?:[^"\\]|\\.)*")', answer["note"])[1])


async def record_of(folder: str) -> dict:
    return (await files.get_file_metadata(await id_of(folder), ["json"]))["json"]


async def names_in(directory: str) -> list[str]:
    page = await files.list_children(directory, attributes=("name",), limit=1000, offset=0)
    return [c["name"] for c in page["children"]]


async def crafted(
    space: str,
    probe: str,
    made: list[str],
    *,
    until: float,
    deleted: float,
    holds: str | None = "a.txt",
) -> str:
    """A folder of the trash made by hand, as the server makes one; its path."""
    name = f"{stamp(until)}--{stamp(deleted)}--{secrets.token_hex(4)}"
    path = f"/{space}/{trash.TRASH}/{name}"
    folder = (await files.create_directory(path))["fileId"]
    made.append(path)  # to be cleaned up, whatever happens next
    held = "gone"
    if holds:
        held = await files.create_file(f"{path}/{holds}", "crafted")
    record = {
        "made_by": "onedata-mcp",
        "deleted_from": f"{probe}/{holds or 'a.txt'}",
        "deleted_id": held,
        "deleted_at": stamp(deleted),
        "keep_until": stamp(until),
    }
    await files.set_file_metadata(folder, "json", json.dumps(record))
    return path


async def clean_up(space: str, probe: str, probe_id: str, made: list[str], had_trash: bool) -> None:
    root = f"/{space}/{trash.TRASH}"
    for name in await names_in(root) if await there(root) else []:
        path = f"{root}/{name}"
        ours = path in made
        if not ours and ENTRY.fullmatch(name):
            record = await record_of(path)
            ours = str((record or {}).get("deleted_from", "")).startswith(f"{probe}/")
        if ours:
            await files.delete_file(await id_of(path))
    await files.delete_file(probe_id)
    left = await names_in(root) if await there(root) else None
    if left == [] and not had_trash:
        await files.delete_file(await id_of(root))
        left = None
    print(f"cleaned up; the trash holds now: {left}")


@pytest.mark.asyncio
async def test_the_three_levels() -> None:
    space = os.environ.get(SPACE_ENV, "").strip()
    assert space, f"{SPACE_ENV} must name a space the local provider supports"
    root = f"/{space}/{trash.TRASH}"
    had_trash = await there(root) is not None
    probe = f"/{space}/protection-live-{int(time.time())}-{secrets.token_hex(4)}"
    probe_id = (await files.create_directory(probe))["fileId"]
    made: list[str] = []
    print(f"probe {probe}; a trash was there before: {had_trash}")
    try:
        off, open_, only = server("off"), server("trash"), server("trash_only")
        for name in ("run/log_1.txt", "run/log_2.txt", "run/notes.md", "a.txt", "b.txt", "c.txt"):
            await files.create_file(f"{probe}/{name}", name, create_parents=True)

        print("\n== off")
        before = await names_in(root) if had_trash else []
        answer = await done(off, "delete_file", file_id_or_path=f"{probe}/run")
        assert answer["note"].startswith("It is removed for good, at every site.")
        assert "name it in your answer" in answer["note"] and await there(f"{probe}/run") is None
        assert (await names_in(root) if await there(root) else []) == before
        assert "already exists" in await refused(
            off, "copy_file", src_path=f"{probe}/a.txt", dst_path=f"{probe}/b.txt"
        )

        print("\n== trash")
        a_id = await id_of(f"{probe}/a.txt")
        start = await now_of_onedata(probe)
        answer = await done(open_, "delete_file", file_id_or_path=f"{probe}/a.txt")
        place = lies_at(answer)
        folder = place.rsplit("/", 1)[0]
        until, deleted = ENTRY.fullmatch(folder.rsplit("/", 1)[1]).groups()
        record = await record_of(folder)
        print(f"  folder {folder}\n  record {record}")
        assert record["deleted_from"] == f"{probe}/a.txt" and record["deleted_id"] == a_id
        assert (record["deleted_at"], record["keep_until"]) == (deleted, until)
        assert (
            abs(datetime.strptime(deleted, "%Y%m%d-%H%M%S").replace(tzinfo=UTC).timestamp() - start)
            < 120
        )
        assert f"wants it back, until {trash._date(until)}: move_file(" in answer["note"]
        message = await refused(open_, "delete_file", file_id_or_path=place)
        assert f"at least until {trash._date(until)}" in message and "forever" not in message
        failed, moved = await call(open_, "move_file", src_path=place, dst_path=f"{probe}/a.txt")
        assert not failed, moved  # it answers with the id
        assert await id_of(f"{probe}/a.txt") == a_id
        print(f"  after putting back, the folder holds {await names_in(folder)}")

        answer = await done(open_, "delete_file", file_id_or_path=f"{probe}/b.txt", forever=True)
        assert answer["note"].startswith("It is removed for good")
        assert await there(f"{probe}/b.txt") is None
        answer = await done(open_, "delete_file", file_id_or_path=f"{probe}/a.txt")
        await done(open_, "delete_file", file_id_or_path=lies_at(answer), forever=True)
        assert await there(lies_at(answer)) is None

        print("\n== trash_only")
        answer = await done(only, "delete_file", file_id_or_path=f"{probe}/c.txt")
        place = lies_at(answer)
        assert "only the user can remove it for good" in answer["note"]
        await refused(only, "delete_file", file_id_or_path=place)
        await refused(only, "delete_file", file_id_or_path=place, forever=True)
        for level in (off, open_, only):
            assert "trash itself" in await refused(level, "delete_file", file_id_or_path=root)
            assert "whole space" in await refused(level, "delete_file", file_id_or_path=f"/{space}")
        assert await there(place) is not None
        await files.create_file(f"{probe}/new.txt", "new content")
        await files.create_file(f"{probe}/old.txt", "old")
        answer = await done(
            only,
            "copy_file",
            src_path=f"{probe}/new.txt",
            dst_path=f"{probe}/old.txt",
            said_of_existing="replace old.txt",
        )
        assert "is kept at least until" in answer["replaced"]

        print("\n== never")
        await files.create_file(f"{probe}/kept.txt", "kept")
        answer = await done(
            server("trash_only", "never"), "delete_file", file_id_or_path=f"{probe}/kept.txt"
        )
        assert lies_at(answer).split("/")[3].startswith("never--") and "UTC" not in answer["note"]

        print("\n== emptying")
        now = await now_of_onedata(probe)
        over = await crafted(space, probe, made, until=now - 7200, deleted=now)
        empty = await crafted(space, probe, made, until=now - 7200, deleted=now, holds=None)
        changed = await crafted(space, probe, made, until=now - 7200, deleted=now - 3600)
        grace = await crafted(space, probe, made, until=now - 1800, deleted=now)
        foreign = f"{root}/protection-live-foreign-{secrets.token_hex(4)}"
        await files.create_directory(foreign)
        made.append(foreign)
        listed = await files.list_children(
            root, attributes=("name", "mtime", "ctime"), limit=1000, offset=0
        )
        print(f"  the trash lists: {[c['name'] for c in listed['children']]}")
        await files.create_file(f"{probe}/d.txt", "d")
        began = time.monotonic()
        await done(only, "delete_file", file_id_or_path=f"{probe}/d.txt")
        print(f"  the deletion with emptying took {time.monotonic() - began:.1f} s")
        assert await there(over) is None and await there(empty) is None
        assert all([await there(p) for p in (changed, grace, foreign)])

        print("\n== emptying after a deletion with forever")
        over = await crafted(
            space, probe, made, until=now - 7200, deleted=await now_of_onedata(probe)
        )
        await files.create_file(f"{probe}/e.txt", "e")
        await done(open_, "delete_file", file_id_or_path=f"{probe}/e.txt", forever=True)
        assert await there(over) is None
        assert not [n for n in await names_in(root) if n.startswith((".now-", ".new-"))]
    finally:
        await clean_up(space, probe, probe_id, made, had_trash)
