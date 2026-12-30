"""The metadata search reads eight files at once and answers as if it read one after another, and it
ends after `ONEDATA_MCP_SEARCH_MAX_S` seconds with what it has read (design/70, M-236)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import anyio
import httpx
import pytest

from onedata_mcp import limits
from onedata_mcp.api import metadata
from test.unit.api.said_support import Fed, fed
from test.unit.k2val.fakefed import error

__all__ = ["fed"]  # the fixture


class Provider:
    """The fake federation with its metadata reads delayed, and its requests counted."""

    def __init__(self, fed: Fed, monkeypatch: pytest.MonkeyPatch) -> None:
        self.at_work = self.most = 0
        self.read: list[int] = []  # the files whose metadata was asked for, by number
        self.number: dict[str, int] = {}
        self.wait: Callable[[int], float | None] = lambda _: 0.001  # None: no answer ever
        self.failing: set[int] = set()
        self.listing_answers = True
        real = Fed.__call__

        async def call(this: Fed, request: httpx.Request) -> httpx.Response:
            self.at_work += 1
            self.most = max(self.most, self.at_work)
            try:
                path = request.url.path
                if "/metadata/" in path:
                    index = self.number[path.split("/data/")[1].split("/")[0]]
                    self.read.append(index)
                    if (wait := self.wait(index)) is None:
                        await asyncio.Event().wait()
                    await asyncio.sleep(wait or 0)
                    if index in self.failing:
                        return error(500, "eio")
                elif path.endswith("/files") and not self.listing_answers:
                    await asyncio.Event().wait()
                return await real(this, request)
            finally:
                self.at_work -= 1

        monkeypatch.setattr(Fed, "__call__", call)
        self.fed = fed

    def files(self, n: int, *, matching: Callable[[int], bool] = lambda i: i % 2 == 1) -> None:
        for i in range(n):
            meta = {"stage": "raw" if matching(i) else "done"}
            self.number[self.fed.file(f"/sp/d/f{i:02}.dat", meta=meta).fid] = i


@pytest.fixture
def provider(fed: Fed, monkeypatch: pytest.MonkeyPatch) -> Provider:
    monkeypatch.delenv(limits.SEARCH_TIME_ENV, raising=False)
    monkeypatch.delenv(limits.SEARCH_ENV, raising=False)
    return Provider(fed, monkeypatch)


async def search(**options: Any) -> dict[str, Any]:
    return await metadata.query_by_metadata("sp", "stage=raw", **options)


def names(answer: dict[str, Any]) -> list[str]:
    return [m["path"].rsplit("/", 1)[1] for m in answer["matches"]]


def test_unset_the_search_takes_45_seconds_at_most_and_reads_8_at_once() -> None:
    assert (metadata.MAX_S, metadata.READS_AT_ONCE) == (45, 8)


@pytest.mark.asyncio
async def test_eight_are_read_at_once_and_the_matches_keep_the_listings_order(
    provider: Provider,
) -> None:
    provider.files(40)
    provider.wait = lambda i: (40 - i) * 0.001  # a later file answers sooner
    answer = await search()
    assert names(answer) == [f"f{i:02}.dat" for i in range(1, 40, 2)]
    assert (answer["files_visited"], answer["truncated"]) == (40, False)
    assert "not_searched" not in answer
    assert provider.most == metadata.READS_AT_ONCE and sorted(provider.read) == list(range(40))


@pytest.mark.asyncio
async def test_where_it_has_enough_it_answers_as_one_read_after_another(
    provider: Provider,
) -> None:
    """What was read ahead is not counted, and nothing is left at work."""
    provider.files(40)
    answer = await search(max_results=3)
    assert names(answer) == ["f01.dat", "f03.dat", "f05.dat"]
    assert (answer["files_visited"], answer["truncated"]) == (6, True)
    assert provider.at_work == 0 and len(provider.read) <= 5 + metadata.READS_AT_ONCE


@pytest.mark.asyncio
async def test_a_file_that_cannot_be_read_fails_the_search_and_leaves_nothing_at_work(
    provider: Provider,
) -> None:
    provider.files(40)
    provider.failing = {5}
    provider.wait = lambda i: 0.05 if i > 5 else 0.001
    with pytest.raises(Exception, match="eio"):
        await search()
    assert provider.at_work == 0 and max(provider.read) < 5 + metadata.READS_AT_ONCE


@pytest.mark.asyncio
async def test_a_file_behind_where_the_search_stops_fails_nothing(provider: Provider) -> None:
    provider.files(40)
    provider.failing = {6}  # read ahead, and never due
    answer = await search(max_results=2)
    assert names(answer) == ["f01.dat", "f03.dat"] and provider.at_work == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("answered", "said"),
    [(10, "the files after the first 10"), (0, "any file")],
    ids=["some were read", "none was"],
)
async def test_past_its_time_it_answers_with_what_it_has_read(
    provider: Provider, monkeypatch: pytest.MonkeyPatch, answered: int, said: str
) -> None:
    monkeypatch.setenv(limits.SEARCH_TIME_ENV, "1")
    provider.files(30)
    provider.wait = lambda i: 0.001 if i < answered else None
    answer = await search()
    assert names(answer) == [f"f{i:02}.dat" for i in range(1, answered, 2)]
    assert (answer["files_visited"], answer["truncated"]) == (answered, True)
    assert answer["not_searched"] == f"{said}, not reached within 1 s"
    assert provider.at_work == 0 and provider.most <= metadata.READS_AT_ONCE


@pytest.mark.asyncio
async def test_a_listing_without_an_answer_does_not_outlast_the_time(
    provider: Provider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(limits.SEARCH_TIME_ENV, "1")
    provider.files(3)
    provider.listing_answers = False
    answer = await search()
    assert (answer["files_visited"], answer["truncated"]) == (0, True)
    assert answer["not_searched"] == "any file, not reached within 1 s"
    assert provider.at_work == 0


@pytest.mark.asyncio
async def test_what_was_too_deep_and_what_was_not_reached_are_both_said(
    provider: Provider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(limits.SEARCH_TIME_ENV, "1")
    provider.number[provider.fed.file("/sp/d/a/deep.dat", meta={}).fid] = 100
    provider.files(12)
    provider.wait = lambda i: 0.001 if i < 4 else None
    answer = await search(path="/d", max_depth=1)
    assert answer["truncated"] is True
    assert answer["not_searched"] == (
        "1 file deeper than max_depth=1; the files after the first 5, not reached within 1 s"
    )


@pytest.mark.asyncio
async def test_a_session_that_ends_leaves_no_read_at_work(provider: Provider) -> None:
    """The server cancels the call by its scope."""
    provider.files(30)
    provider.wait = lambda i: 0.001 if i < 4 else None
    before = len(asyncio.all_tasks())
    with anyio.move_on_after(0.5) as scope:
        await search()
    assert scope.cancelled_caught
    for _ in range(20):
        await asyncio.sleep(0)
    assert provider.at_work == 0 and len(asyncio.all_tasks()) == before
