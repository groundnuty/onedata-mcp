"""The in-process server offers what the checkout path offers for the same tree (design/10, "A
flag-gated tool in process"): PPAM's A3 set offers `get_file_id`, which this code registers only
under the preview flag. The checkout path (`serve_checkout.py --preview`) registers it and keeps
the base instructions; the in-process server must too, for the API legs (`app.build_app`) and for
the Claude and CLI legs (`mcp_http`)."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from benchmark.k2val import server_under_test as sut
from benchmark.k2val.app import build_app
from benchmark.k2val.protection import own_default
from benchmark.k2val.recording import RecordingApp
from benchmark.k2val.surfaces import RECORDED_SURFACES, surface_sha
from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED
from test.unit.k2val.conftest import LOCAL_HOST, TOKEN_LOCAL, ZONE_HOST

ROOT = Path(__file__).resolve().parents[3]
A3_SET = frozenset({"get_file_id", "list_user_spaces", "move_file", "set_file_metadata"})
RECORDED = sorted(RECORDED_SURFACES.items(), key=lambda kv: kv[1][0])


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", LOCAL_HOST)
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", TOKEN_LOCAL)
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", ZONE_HOST)
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", TOKEN_LOCAL)
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    return build_app()


@pytest.fixture(scope="module")
def checkout_rows() -> dict[frozenset[str], tuple[list[dict], str]]:
    """Every recorded set as the checkout path lists it for this tree: the shim's
    `--offline-rows` of this checkout, the preview flag on exactly when the set needs it (a
    process per set, run side by side)."""

    def rows(tools: frozenset[str]) -> tuple[list[dict], str]:
        preview = sut.needs_preview(tools)
        return sut.offline_rows(
            ROOT, Path(sys.executable), tools, preview=preview, protection=own_default()
        )

    sets = [tools for tools, _ in RECORDED]
    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(zip(sets, pool.map(rows, sets), strict=True))


def _rows(listing) -> list[dict]:
    from benchmark.k2val.surfaces import manifest_text

    return json.loads(manifest_text(listing))


@pytest.mark.asyncio
async def test_the_in_process_app_offers_ppam_a3_with_its_recorded_surface(app) -> None:
    """Phase B round 1's A3 trials were refused before any model call: the in-process app did
    not register `get_file_id`."""
    listing = await RecordingApp(app, allowed=A3_SET).list_tools()
    assert sorted(t.name for t in listing) == sorted(A3_SET)
    assert surface_sha(listing) == RECORDED_SURFACES[A3_SET][1]


@pytest.mark.asyncio
async def test_the_in_process_app_registers_what_main_registers_with_the_preview_flag(app) -> None:
    names = {t.name for t in await app.list_tools()}
    assert names == set(ALL_KNOWN | FLAG_GATED)


def test_the_in_process_instructions_are_mains_base_text_read_without_importing_main() -> None:
    from benchmark.k2val.app import base_instructions

    tree = ast.parse((ROOT / "onedata_mcp/main.py").read_text(encoding="utf-8"))
    (value,) = [
        ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        and [getattr(t, "id", None) for t in node.targets] == ["_BASE_INSTRUCTIONS"]
    ]
    assert base_instructions() == value and value.strip()
    assert build_app().instructions == value


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tools", "name", "recorded"),
    [(t, n, h) for t, (n, h) in RECORDED],
    ids=[n for _, (n, _) in RECORDED],
)
async def test_every_recorded_set_is_offered_in_process_as_the_checkout_path_offers_it(
    app, checkout_rows, tools, name, recorded
) -> None:
    """For every recorded set on this tree: the in-process listing (the API legs' app, filtered
    per scenario) equals the shim's `--offline-rows` listing of this checkout, with the preview
    flag exactly when the set needs it, and both hash to the recorded surface."""
    listing = await RecordingApp(app, allowed=tools).list_tools()
    theirs, their_sha = checkout_rows[tools]
    assert _rows(listing) == theirs, name
    assert surface_sha(listing) == their_sha == recorded, name


# --- mcp_http: the Claude and CLI legs' in-process server -----------------------------------------

_SERVED = """
import hashlib, json, os, sys
os.environ.update({
    "ONEDATA_MCP_DOTENV": "0",
    "ONEDATA_ONEPROVIDER_HOST": "https://oneprovider.invalid",
    "ONEDATA_ONEPROVIDER_TOKEN": "dummy-token",
    "ONEDATA_ALLOW_INSECURE_TLS": "false",
    "ONEDATA_MCP_TOOLS": sys.argv[1],
})
if len(sys.argv) > 2:
    os.environ["ONEDATA_MCP_EXPERIMENTAL"] = sys.argv[2]
import asyncio
from benchmark.k2val.mcp_http import load_served_server
from benchmark.k2val.surfaces import surface_sha
wanted = {t for t in sys.argv[1].split(",") if t}
main_module, preview, reset = load_served_server(wanted)
listing = asyncio.run(main_module.mcp.list_tools())
print(json.dumps({
    "names": sorted(t.name for t in listing),
    "surface_sha": surface_sha(listing),
    "instructions": main_module.mcp.instructions,
    "base": main_module._BASE_INSTRUCTIONS,
    "preview": preview,
    "reset": reset,
    "flag": os.environ.get("ONEDATA_MCP_EXPERIMENTAL"),
}))
"""


def _served(tools: frozenset[str], *flag: str) -> dict:
    """What `mcp_http.serve` would serve for this set, in a fresh process (main builds its
    server on import, from the environment of that moment)."""
    out = subprocess.run(
        [sys.executable, "-c", _SERVED, ",".join(sorted(tools)), *flag],
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
        timeout=180,
    )
    assert out.returncode == 0, out.stderr[-2000:]
    return json.loads(out.stdout.splitlines()[-1])


def test_mcp_http_serves_a3_with_the_preview_flag_and_the_base_instructions() -> None:
    from benchmark.k2val.app import base_instructions

    served = _served(A3_SET)
    assert served["names"] == sorted(A3_SET)
    assert served["surface_sha"] == RECORDED_SURFACES[A3_SET][1]
    assert served["preview"] is True and served["reset"] is True and served["flag"] == "1"
    assert served["instructions"] == served["base"] == base_instructions()


@pytest.mark.parametrize("flag", [(), ("1",)], ids=["unset", "left-over"])
def test_mcp_http_serves_a_set_without_a_flag_gated_tool_with_the_flag_off(flag) -> None:
    """A set that needs no preview tool is served as the shim serves it: the flag off (a value
    left over in the environment is dropped), the base instructions."""
    tools = frozenset({"list_user_spaces", "move_file"})
    served = _served(tools, *flag)
    assert served["names"] == sorted(tools)
    assert served["preview"] is False and served["reset"] is None and served["flag"] is None
    assert served["instructions"] == served["base"]
