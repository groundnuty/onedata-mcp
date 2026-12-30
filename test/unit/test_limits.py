"""The limits that a user may set on how many files one call takes on (design/70): unset they are
what they were, a value that cannot be one stops the server, and each is applied where it says."""

from __future__ import annotations

import pytest
from fastmcp import Client, FastMCP

from onedata_mcp import limits, main
from onedata_mcp.api import metadata, named_sites, site_storage
from test.unit.api.said_support import Fed, app, done, fed, refused
from test.unit.k2val.fakefed import LOCAL_ID, OWNER_ID

__all__ = ["app", "fed"]  # the fixtures

HERE, THERE = "vistula-dc", "nordic-marine-dc"


@pytest.fixture(autouse=True)
def _unset(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in limits.MOST:
        monkeypatch.delenv(name, raising=False)


def test_unset_each_is_what_it_was() -> None:
    assert limits.check({}) == {}
    assert (metadata.MAX_FILES_VISITED, named_sites.MOST_FILES, site_storage.MAX_FILES) == (
        1000,
        50,
        200,
    )
    assert limits.limit_of(limits.FREE_ENV, 200, {limits.FREE_ENV: " "}) == 200


@pytest.mark.parametrize("name", sorted(limits.MOST))
def test_what_may_be_set(name: str) -> None:
    most = limits.MOST[name]
    assert limits.check({name: "1"}) == {name: 1}
    assert limits.check({name: str(most)}) == {name: most}
    for given in ("0", "-1", "1.5", "all", str(most + 1), "9999999"):
        what = "seconds" if name == limits.SEARCH_TIME_ENV else "files"
        with pytest.raises(ValueError, match=f"{name} must be a number of {what} from 1 to {most}"):
            limits.check({name: given})


def test_the_server_refuses_to_start_on_a_limit_it_cannot_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(limits.SEARCH_ENV, "many")
    with pytest.raises(ValueError, match=limits.SEARCH_ENV):
        main._create_onedata_mcp_server()


@pytest.mark.asyncio
@pytest.mark.parametrize(("set_to", "read", "cut"), [(None, 3, False), ("2", 2, True)])
async def test_the_search_reads_as_many_files_as_set(
    fed: Fed, monkeypatch: pytest.MonkeyPatch, set_to: str | None, read: int, cut: bool
) -> None:
    if set_to:
        monkeypatch.setenv(limits.SEARCH_ENV, set_to)
    for name in "abc":
        fed.file(f"/sp/d/{name}.dat", meta={"stage": "raw"})
    found = await metadata.query_by_metadata("sp", "stage=raw")
    assert (found["files_visited"], found["truncated"], len(found["matches"])) == (read, cut, read)


@pytest.mark.asyncio
@pytest.mark.parametrize(("set_to", "asked"), [(None, True), ("1", False)])
async def test_the_site_check_looks_at_as_many_files_as_set(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch, set_to: str | None, asked: bool
) -> None:
    if set_to:
        monkeypatch.setenv(limits.SITE_CHECK_ENV, set_to)
    fed.file("/sp/d/run/a.dat", meta={"sites": [HERE, THERE]})
    fed.file("/sp/d/run/b.dat", meta={"sites": HERE})
    to_there = {"file_id_or_path": "/sp/d/run", "target_provider_id": THERE}
    async with Client(app) as client:
        if asked:
            said = await refused(client, "schedule_file_replication", **to_there)
            assert "the metadata of b.dat say" in said
        else:
            answer = await done(client, "schedule_file_replication", **to_there)
            assert "only the first 1 files were looked at" in str(answer)


@pytest.mark.asyncio
@pytest.mark.parametrize(("set_to", "goes"), [(None, True), ("2", True), ("1", False)])
async def test_free_storage_takes_on_as_many_files_as_set(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch, set_to: str | None, goes: bool
) -> None:
    if set_to:
        monkeypatch.setenv(limits.FREE_ENV, set_to)
    for name in "ab":
        fed.file(f"/sp/d/{name}.dat").blocks = {LOCAL_ID: [[0, 4]], OWNER_ID: [[0, 4]]}
    async with Client(app) as client:
        freed = {"file_id_or_path": "/sp/d", "site": HERE}
        if goes:
            assert (await done(client, "free_storage_at_site", **freed))["freed_files"] == 2
        else:
            said = await refused(client, "free_storage_at_site", **freed)
            assert "holds more than 1 files, the most that one call can check" in said
