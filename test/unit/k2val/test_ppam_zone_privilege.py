"""The Onezone admin privilege `oz_spaces_list` that valfed grants its user (design/21) changes no
master tool's answer: it governs one endpoint, Onezone's admin listing `GET /spaces` (onezone
swagger, `list_spaces`), and master's tools never request it. Each tool that lists or names a
space is called here through the real tool modules, on the fake federation, and every request
is checked. No network."""

from __future__ import annotations

import pytest

from test.unit.k2val.fakefed import ZONE_HOST

ADMIN_LISTING = "/api/v3/onezone/spaces"


@pytest.mark.asyncio
async def test_master_never_reads_the_onezone_admin_listing(fed, api, tools_app) -> None:
    fed.list_spaces = True  # the zone answers each space's details, as for a member
    root = fed.roots["k2val-glm"]
    fid = await api.create_reg("owner", root, "x.dat")
    await api.put("owner", fid, b"abc", None)
    calls = [
        ("list_user_spaces", {}),
        ("list_space_providers", {"space_id": "k2val-glm"}),
        ("list_space_transfers", {"space_id": "k2val-glm", "state": "ended"}),
        ("get_file_distribution", {"file_id_or_path": "/k2val-glm/x.dat"}),
    ]
    for name, args in calls:
        await tools_app.call_tool(name, args)
    zone = [(m, p) for m, host, p in fed.requests if host == ZONE_HOST]
    assert zone, "the tools read each space's details at the zone"
    assert all(p != ADMIN_LISTING for _, p in zone)
    # what they do read there is each space's details, which a member may read either way
    assert {p.rsplit("/", 1)[0] for _, p in zone if p.startswith(ADMIN_LISTING + "/")} == {
        ADMIN_LISTING
    }
