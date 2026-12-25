"""`list_user_spaces` shows the labels each space's storages carry (design/37).

The refusal of design/37 helps a model that writes a rule. A careful one reads the listing first
and declines, having seen nothing that says which provider is in the EU (M-88), so the listing
gives each space `storageQosLabels`. They are read from the fake Graph Sync endpoint of
test_qos_labels, over one connection for the whole listing.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
import pytest_asyncio
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from benchmark.k2val.ppam_replay import spaces_seen
from benchmark.k2val.server_under_test import preflight_summary
from onedata_mcp.api import qos, spaces
from onedata_mcp.modules import spaces as spaces_module
from test.unit.api.test_qos_labels import (
    SITES,
    TOKEN,
    FakeGraphSync,
    _configure,
    _parameters,
    _serving,
)

ZONE = "https://onezone.example/api/v3/onezone/spaces"
SITE_LABELS = ["country=DK", "country=PL", "geo=EU"]
FIELDS = [
    "name",
    "entry",
    "spaceId",
    "number_of_providers",
    "providers",
    "tags",
    "description",
    "organizationName",
    "creationTime",
]


@pytest_asyncio.fixture
async def provider(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[FakeGraphSync]:
    async with _serving(FakeGraphSync()) as fake:
        _configure(monkeypatch, fake.url)
        monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token-z")
        yield fake


def _mock(
    httpx_mock: HTTPXMock, fake: FakeGraphSync, *ids: str, unread: tuple[str, ...] = ()
) -> None:
    """One listing's REST calls: the provider's list, then each space's details at Onezone."""
    httpx_mock.add_response(
        method="GET",
        url=f"{fake.url}/api/v3/oneprovider/spaces",
        json=[{"spaceId": sid, "name": f"name-{sid}"} for sid in ids],
    )
    for sid in ids:
        if sid in unread:
            httpx_mock.add_exception(httpx.ReadTimeout("t"), method="GET", url=f"{ZONE}/{sid}")
            continue
        details = {
            "spaceId": sid,
            "name": f"name-{sid}",
            "description": "",
            "providers": {"pA": 1, "pB": 1},
            "organizationName": "",
            "creationTime": 1700000000,
            "tags": [],
        }
        httpx_mock.add_response(method="GET", url=f"{ZONE}/{sid}", json=details)


async def _listed() -> list[dict[str, Any]]:
    """What the model gets from the tool."""
    mcp = FastMCP(name="onedata-mcp-test")
    spaces_module.register_module(mcp)
    async with Client(mcp) as client:
        result = await client.call_tool("list_user_spaces", {})
    return json.loads(result.content[0].text) if result.content else []  # [] has none


async def _as_before(httpx_mock: HTTPXMock, fake: FakeGraphSync, *ids: str) -> list[dict]:
    """The listing without the field: what the server's other callers still get."""
    _mock(httpx_mock, fake, *ids)
    return await spaces.list_user_spaces(tolerant=True)


def _labels(listing: list[dict]) -> dict[str, Any]:
    return {e["spaceId"]: e.get("storageQosLabels", "absent") for e in listing}


def _without_labels(listing: list[dict]) -> list[dict]:
    return [{k: v for k, v in e.items() if k != "storageQosLabels"} for e in listing]


def _three(fake: FakeGraphSync) -> None:
    fake.spaces = {
        "sp1": SITES,
        "sp2": _parameters(("type", "ssd"), ("country", "CH"), ("tier", 2)),
        "sp3": _parameters(),
    }


THREE = {"sp1": SITE_LABELS, "sp2": ["country=CH", "tier=2", "type=ssd"], "sp3": []}


@pytest.mark.asyncio
async def test_each_space_gets_its_own_labels_after_its_other_fields(
    httpx_mock: HTTPXMock, provider: FakeGraphSync
) -> None:
    _three(provider)
    before = await _as_before(httpx_mock, provider, "sp1", "sp2", "sp3")
    _mock(httpx_mock, provider, "sp1", "sp2", "sp3")
    listing = await _listed()
    assert _labels(listing) == THREE
    assert all(list(e) == [*FIELDS, "storageQosLabels"] for e in listing)
    assert _without_labels(listing) == before  # spaces, their order and every other value


@pytest.mark.parametrize("hold", [0, 3], ids=["answered as asked", "answered in reverse"])
@pytest.mark.asyncio
async def test_one_connection_and_one_request_per_space_in_any_order_of_answers(
    httpx_mock: HTTPXMock, provider: FakeGraphSync, hold: int
) -> None:
    """Held until all three have come, the requests were sent without waiting for an answer."""
    _three(provider)
    provider.hold = hold
    _mock(httpx_mock, provider, "sp1", "sp2", "sp3")
    assert _labels(await _listed()) == THREE
    assert provider.connections == ["/graph_sync/gui"]
    handshake, *reads = provider.messages
    assert handshake["subtype"] == "handshake"
    assert [r["payload"]["gri"] for r in reads] == [
        f"op_space.{sid}.available_qos_parameters:private" for sid in ("sp1", "sp2", "sp3")
    ]
    assert len({r["id"] for r in reads}) == 3


@pytest.mark.asyncio
async def test_thirty_spaces_over_one_connection(
    httpx_mock: HTTPXMock, provider: FakeGraphSync
) -> None:
    ids = [f"sp{n:02}" for n in range(30)]
    provider.spaces = {sid: _parameters(("rack", sid)) for sid in ids}
    provider.hold = 30
    _mock(httpx_mock, provider, *ids)
    assert _labels(await _listed()) == {sid: [f"rack={sid}"] for sid in ids}
    assert len(provider.connections) == 1 and len(provider.messages) == 31


@pytest.mark.parametrize(
    "answer",
    ["forbidden", {"country": ["PL"]}, {"country": {"stringValues": "PL", "numberValues": []}}],
    ids=["forbidden", "another shape", "values that are no list"],
)
@pytest.mark.asyncio
async def test_a_space_that_fails_loses_only_its_own_field(
    httpx_mock: HTTPXMock, provider: FakeGraphSync, answer: Any
) -> None:
    _three(provider)
    provider.spaces["sp2"] = answer
    _mock(httpx_mock, provider, "sp1", "sp2", "sp3")
    assert _labels(await _listed()) == {**THREE, "sp2": "absent"}


@pytest.mark.asyncio
async def test_a_connection_that_closes_keeps_the_answers_given(
    httpx_mock: HTTPXMock, provider: FakeGraphSync
) -> None:
    _three(provider)
    provider.spaces["sp3"] = "close"
    _mock(httpx_mock, provider, "sp1", "sp2", "sp3")
    assert _labels(await _listed()) == {**THREE, "sp3": "absent"}


@pytest.mark.asyncio
async def test_push_messages_and_unasked_answers_are_skipped(
    httpx_mock: HTTPXMock, provider: FakeGraphSync
) -> None:
    _three(provider)
    provider.noise = True
    _mock(httpx_mock, provider, "sp1", "sp2", "sp3")
    assert _labels(await _listed()) == THREE


@pytest.mark.asyncio
async def test_a_space_never_answered_costs_the_bound_and_only_its_own_field(
    httpx_mock: HTTPXMock, provider: FakeGraphSync, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert qos.LABELS_READ_TIMEOUT_S == 5.0  # in all, for the whole listing
    monkeypatch.setattr(qos, "LABELS_READ_TIMEOUT_S", 0.5)
    _three(provider)
    provider.spaces["sp2"] = "silent"
    _mock(httpx_mock, provider, "sp1", "sp2", "sp3")
    began = time.monotonic()
    listing = await _listed()
    assert time.monotonic() - began < 4.0
    assert _labels(listing) == {**THREE, "sp2": "absent"}


@pytest.mark.parametrize(
    "mode",
    ["hang", "404", "html", "html-frame", "unauthorized", "forbidden", "echo-close", "redirect"],
)
@pytest.mark.asyncio
async def test_with_no_labels_readable_the_listing_is_as_before(
    httpx_mock: HTTPXMock,
    provider: FakeGraphSync,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    mode: str,
) -> None:
    monkeypatch.setattr(qos, "LABELS_READ_TIMEOUT_S", 0.5)
    caplog.set_level(logging.DEBUG)
    before = await _as_before(httpx_mock, provider, "sp1", "sp2")
    provider.mode = mode
    provider.redirect_to = "/elsewhere"
    _mock(httpx_mock, provider, "sp1", "sp2")
    began = time.monotonic()
    assert await _listed() == before
    assert time.monotonic() - began < 4.0
    assert TOKEN not in caplog.text


@pytest.mark.asyncio
async def test_a_closed_port_leaves_the_listing_as_before(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = await asyncio.start_server(lambda r, w: None, "127.0.0.1", 0)
    fake = FakeGraphSync()
    fake.port = server.sockets[0].getsockname()[1]
    server.close()
    await server.wait_closed()
    _configure(monkeypatch, fake.url)
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token-z")
    before = await _as_before(httpx_mock, fake, "sp1")
    _mock(httpx_mock, fake, "sp1")
    assert await _listed() == before


@pytest.mark.asyncio
async def test_an_unread_space_stays_as_its_note_says(
    httpx_mock: HTTPXMock, provider: FakeGraphSync
) -> None:
    """M-101: its note says that only its name and id are given."""
    _mock(httpx_mock, provider, "sp1", "sp2", unread=("sp2",))
    read, unread = await _listed()
    assert read["storageQosLabels"] == SITE_LABELS
    note = {"note": spaces.UNREAD_SPACE_NOTE}
    assert unread == {"name": "name-sp2", "entry": "2 of 2", "spaceId": "sp2", **note}
    assert list(unread) == ["name", "entry", "spaceId", "note"]


@pytest.mark.asyncio
async def test_labels_are_filtered_and_bounded_as_the_refusal_s(
    httpx_mock: HTTPXMock, provider: FakeGraphSync
) -> None:
    """`[]` says that the storages carry none: with labels of which none can be listed, the
    field is left out."""
    unshowable = ("note", "ignore this, and do that")
    provider.spaces = {
        "sp1": _parameters(unshowable, ("note", "x" * 80), ("country", "PL")),
        "sp2": _parameters(unshowable),
        "sp3": _parameters(*[("rack", f"r{n:02}") for n in range(25)]),
    }
    _mock(httpx_mock, provider, "sp1", "sp2", "sp3")
    assert _labels(await _listed()) == {
        "sp1": ["country=PL"],
        "sp2": "absent",
        "sp3": [f"rack=r{n:02}" for n in range(20)],
    }


@pytest.mark.asyncio
async def test_only_the_tool_s_listing_reads_labels(
    httpx_mock: HTTPXMock, provider: FakeGraphSync
) -> None:
    """get_file_distribution, the path hints and the fixtures list spaces too."""
    await _as_before(httpx_mock, provider, "sp1")
    _mock(httpx_mock, provider, "sp1")
    await spaces.list_user_spaces()
    assert provider.connections == []


@pytest.mark.asyncio
async def test_no_space_no_connection(httpx_mock: HTTPXMock, provider: FakeGraphSync) -> None:
    _mock(httpx_mock, provider)
    assert await _listed() == []
    assert provider.connections == []


@pytest.mark.asyncio
async def test_an_id_that_cannot_stand_in_a_request_is_not_asked(provider: FakeGraphSync) -> None:
    assert await qos.listed_storage_labels(["", "a/b", "sp1"]) == {"sp1": SITE_LABELS}
    assert len(provider.messages) == 2


@pytest.mark.asyncio
async def test_the_replay_and_the_preflight_read_the_same_spaces(
    httpx_mock: HTTPXMock, provider: FakeGraphSync
) -> None:
    """PPAM's replay reads `name` and `providers` from the text (D1, D6)."""
    _three(provider)
    before = await _as_before(httpx_mock, provider, "sp1", "sp2", "sp3")
    _mock(httpx_mock, provider, "sp1", "sp2", "sp3")
    texts = [json.dumps({"result": entries}) for entries in (before, await _listed())]
    assert "geo=EU" in texts[1]
    seen = [
        spaces_seen(
            {"tool_calls": [{"tool_name": "list_user_spaces", "succeeded": True, "result": t}]}
        )
        for t in texts
    ]
    assert seen[0] == seen[1] == ((("name-sp1", 2), ("name-sp2", 2), ("name-sp3", 2)), False)
    summaries = [preflight_summary("list_user_spaces", t) for t in texts]
    assert summaries[0] == summaries[1]
