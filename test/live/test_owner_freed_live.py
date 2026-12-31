"""Live test of the readiness tools on a file whose origin copy was freed (M-254), against the
LOCAL Compose federation.

Skipped unless ONEDATA_MCP_LIVE_OWNER_FREED=1. With it set, the test refuses to run unless
every host it is given (the Oneprovider, the Onezone when one is set, and the source provider) is
local by name and by address.

    make valfed-owner-freed-live        (in the validation federation's omcp-live)

Environment (the usual four, plus):

    ONEDATA_MCP_LIVE_OWNER_FREED_SPACE      name of a space both providers support
    ONEDATA_MCP_LIVE_TRANSFER_SOURCE_HOST   the other provider, where the probe file is made
    ONEDATA_MCP_LIVE_TRANSFER_SOURCE_TOKEN  a token that may write there

The token of the agent's provider needs space_schedule_replication, space_schedule_eviction and
space_manage_qos.

What it settles: that Onedata 25.0 reports, for the provider a file was made at and whose copy was
removed, a readable entry without a block; that removing a copy leaves `mtime` as it was; and what
check_readiness and ensure_readiness then answer, within a minute of the last write and after it.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import secrets
import socket
import time

import pytest
import pytest_asyncio

from benchmark.k2val.federation import FedApi, provider_config
from onedata_mcp.api import readiness, site_storage
from onedata_mcp.api.qos import remove_qos_requirement
from test.live.local_federation import enforce_local_federation

ENABLE = "ONEDATA_MCP_LIVE_OWNER_FREED"
SPACE_ENV = "ONEDATA_MCP_LIVE_OWNER_FREED_SPACE"
SOURCE_HOST_ENV = "ONEDATA_MCP_LIVE_TRANSFER_SOURCE_HOST"
SOURCE_TOKEN_ENV = "ONEDATA_MCP_LIVE_TRANSFER_SOURCE_TOKEN"
SIZE = 262_144
WAIT_S = 120.0
LATELY = "changed within the last 60 s while its owner holds none of it"
WHAT = "the live owner-freed test writes and frees files"

pytestmark = pytest.mark.skipif(
    os.environ.get(ENABLE) != "1", reason=f"live test: set {ENABLE}=1 (local Compose only)"
)


def federation_urls() -> dict[str, str]:
    urls = {
        "ONEDATA_ONEPROVIDER_HOST": os.environ.get("ONEDATA_ONEPROVIDER_HOST", ""),
        SOURCE_HOST_ENV: os.environ.get(SOURCE_HOST_ENV, ""),
    }
    if os.environ.get("ONEDATA_ONEZONE_HOST"):
        urls["ONEDATA_ONEZONE_HOST"] = os.environ["ONEDATA_ONEZONE_HOST"]
    return urls


def enforce_local(monkeypatch: pytest.MonkeyPatch, resolve=socket.getaddrinfo) -> None:  # noqa: ANN001
    """The shared guard over every host this test uses (`resolve` is for the unit tests)."""
    enforce_local_federation(monkeypatch, federation_urls(), resolve, what=WHAT)


@pytest.fixture(autouse=True)
def _local_federation_only(monkeypatch: pytest.MonkeyPatch) -> None:
    enforce_local(monkeypatch)


@pytest.fixture(autouse=True)
def _fresh_state():
    readiness.reset_state()
    yield
    readiness.reset_state()


@pytest.fixture
def space() -> str:
    name = os.environ.get(SPACE_ENV, "").strip()
    if not name:
        pytest.fail(f"{SPACE_ENV} must name a space both providers support", pytrace=False)
    return name


@pytest.fixture
def fed() -> FedApi:
    """`local` is the agent's site; `owner` is where the probe file is made."""
    token = os.environ.get(SOURCE_TOKEN_ENV, "").strip()
    if not token:
        pytest.fail(f"{SOURCE_TOKEN_ENV} must hold a token for the source provider", pytrace=False)
    return FedApi(
        provider_config(
            os.environ["ONEDATA_ONEPROVIDER_HOST"],
            os.environ["ONEDATA_ONEPROVIDER_TOKEN"],
            insecure_tls=False,
        ),
        provider_config(os.environ[SOURCE_HOST_ENV], token, insecure_tls=False),
        poll_s=0.5,
    )


@pytest_asyncio.fixture
async def probes(fed: FedApi):
    """The holds are removed and the files deleted afterwards, whatever failed."""
    made: list[str] = []
    yield made
    for rule_id in list(readiness._rules.values()):
        with contextlib.suppress(Exception):  # cleanup must not hide the test's result
            await remove_qos_requirement(rule_id)
    for file_id in made:
        with contextlib.suppress(Exception):
            await fed.delete("owner", file_id)


@pytest.mark.asyncio
async def test_a_file_freed_at_its_origin_is_ready_once_it_is_quiet(
    fed: FedApi, space: str, probes: list[str]
) -> None:
    name = f"owner-freed-probe-{int(time.time())}-{secrets.token_hex(3)}.dat"
    path = f"/{space}/{name}"
    root = await fed.lookup("owner", f"/{space}")
    assert root is not None, f"space {space} not found at the source provider"
    file_id = await fed.create_reg("owner", root, name)
    probes.append(file_id)
    await fed.put("owner", file_id, secrets.token_bytes(SIZE), 0)
    written = time.monotonic()
    local_id, owner_id = await fed.provider_id("local"), await fed.provider_id("owner")

    async def seen_here() -> bool:
        return await fed.lookup("local", path) == file_id

    await fed.wait_until(seen_here, timeout_s=WAIT_S, what=f"the local provider resolves {path}")
    await fed.replicate("local", file_id, local_id)

    async def whole_here() -> bool:
        dist = await fed.distribution("local", file_id)
        return dist.readable(local_id) and dist.bytes_of(local_id) == SIZE

    await fed.wait_until(whole_here, timeout_s=WAIT_S, what=f"{path} is whole here")
    freed = await site_storage.free_storage_at_site(path, owner_id)
    print(f"free_storage_at_site: {freed}")
    dist = await fed.distribution("local", file_id)
    assert dist.readable(owner_id) and dist.bytes_of(owner_id) == 0, dist.observed()

    extent = [{"dataset": space, "files": [name]}]
    first = await readiness.check_readiness(extent)
    since = time.monotonic() - written
    print(f"check_readiness {since:.0f} s after the write: {first}")
    if since < readiness.QUIET_S - 5:
        assert list(first["not_ready"]) == ["being_written"], first
        assert LATELY in first["advice"] and "at its owner" not in first["advice"], first
    await asyncio.sleep(max(0.0, readiness.QUIET_S + 5 - (time.monotonic() - written)))

    later = await readiness.check_readiness(extent)
    print(f"check_readiness after the quiet time: {later}")
    assert later["ready"] is True, later
    ensured = await readiness.ensure_readiness(extent, 60)
    print(f"ensure_readiness: {ensured}")
    assert ensured["ready"] is True and ensured["held"]["files"] == 1, ensured
