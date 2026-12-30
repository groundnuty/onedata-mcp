"""The run's tool snapshot describes the server the models were served (design/10, "The tool
snapshot of a server under test"). With `--server-checkout` the trials reach that checkout's
server, so its tools are the ones recorded, not the harness's in-process ones. No federation, no
model: the checkout's listing is `server_under_test.offline_rows`, replaced here by a fake except
in the one test that runs the real shim on this tree."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from benchmark.k2val import server_under_test as sut
from benchmark.k2val.config import ServerConf
from benchmark.k2val.run import _tools_snapshot

ROOT = Path(__file__).resolve().parents[3]
HARNESS = {"commit": "h" * 40, "dirty": False}
THE_SERVER = "5" * 40  # the checkout's commit
SCHEMA = {"type": "object", "properties": {"x": {"type": "string"}}}


def in_process(cfg, description: str, parameters: dict | None = None):
    """The harness's own app: it lists a tool for each name of the panel's sets, and notes
    that it was asked."""
    names = sorted(cfg.tools_k2)

    async def list_tools():
        app.listed.append(description)
        return [
            SimpleNamespace(name=n, description=description, parameters=parameters or {})
            for n in names
        ]

    app = SimpleNamespace(list_tools=list_tools, listed=[])
    return app


@pytest.fixture
def app(cfg):
    return in_process(cfg, "the harness's words")


@pytest.fixture
def run_dir(tmp_path: Path) -> Path:
    """The run's artefact directory: apart from the secret files `cfg` writes to tmp_path."""
    path = tmp_path / "run"
    path.mkdir()
    return path


def checkout(commit: str = THE_SERVER, *, dirty: bool = False) -> sut.ServerUnderTest:
    facts = sut.CheckoutFacts("/co", commit, dirty, own=False)
    return sut.ServerUnderTest(ServerConf("/co"), facts, {})


class Listing:
    """A stand-in for `server_under_test.offline_rows`: what the checkout's server lists."""

    def __init__(self) -> None:
        self.description = "the checkout's words"
        self.fail: str | None = None
        self.calls: list[tuple] = []
        self.level: str | None = None

    def __call__(self, checkout, python, tools, *, preview, protection):
        self.calls.append((checkout, python, tuple(tools), preview))
        self.level = protection
        if self.fail:
            raise sut.ServerUnderTestError(self.fail)
        rows = [
            {
                "name": n,
                "description": self.description,
                "inputSchema": SCHEMA,
                "annotations": None,
            }
            for n in sorted(tools)
        ]
        return rows, "0" * 64


@pytest.fixture
def served(monkeypatch) -> Listing:
    listing = Listing()
    monkeypatch.setattr(sut, "offline_rows", listing)
    return listing


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def beside(run_dir: Path) -> list[str]:
    return sorted(p.name for p in run_dir.iterdir() if p.name != "tools_snapshot.json")


# --- which server a snapshot describes -----------------------------------------------------------


@pytest.mark.asyncio
async def test_a_checkout_runs_snapshot_holds_the_servers_tools_not_the_harnesss(
    cfg, app, served, run_dir
) -> None:
    await _tools_snapshot(app, cfg, run_dir, server=checkout(), harness=HARNESS)

    snapshot = read(run_dir / "tools_snapshot.json")
    assert sorted(snapshot["tools"]) == sorted(cfg.tools_k2)
    assert {row["description"] for row in snapshot["tools"].values()} == {"the checkout's words"}
    assert all(row["parameters"] == SCHEMA for row in snapshot["tools"].values())
    assert snapshot["source"] == {
        "kind": "server_under_test",
        "commit": THE_SERVER,
        "dirty": False,
        "own_checkout": False,
    }
    assert app.listed == []  # the in-process app was not asked
    # the same set the in-process snapshot lists, from the checkout's own Python
    ((path, python, tools, preview),) = served.calls
    assert (path, python) == (Path("/co").resolve(), Path("/co/.venv/bin/python"))
    assert tools == tuple(sorted(cfg.tools_k2)) and preview is False


@pytest.mark.asyncio
async def test_an_in_process_runs_snapshot_says_so_and_names_the_harness(
    cfg, app, served, run_dir
) -> None:
    await _tools_snapshot(app, cfg, run_dir, harness=HARNESS)

    snapshot = read(run_dir / "tools_snapshot.json")
    assert snapshot["source"] == {"kind": "in_process", "commit": "h" * 40, "dirty": False}
    assert {row["description"] for row in snapshot["tools"].values()} == {"the harness's words"}
    assert served.calls == []


@pytest.mark.asyncio
async def test_the_source_stays_outside_the_hash_and_the_rows_keep_their_shape(
    cfg, served, run_dir
) -> None:
    """Two servers that list the same tools hash alike, whoever they are: the sha256 covers the
    tool rows (description, parameters) only, as before."""
    served.description = "same words"
    harness_app = in_process(cfg, "same words", SCHEMA)
    here, there = run_dir / "here", run_dir / "there"
    here.mkdir(), there.mkdir()
    await _tools_snapshot(harness_app, cfg, here, harness=HARNESS)
    await _tools_snapshot(harness_app, cfg, there, server=checkout(), harness=HARNESS)

    assert (
        read(here / "tools_snapshot.json")["sha256"]
        == read(there / "tools_snapshot.json")["sha256"]
    )
    assert (
        read(here / "tools_snapshot.json")["tools"] == read(there / "tools_snapshot.json")["tools"]
    )


@pytest.mark.asyncio
async def test_the_shim_lists_this_tree_as_the_in_process_app_does(cfg, monkeypatch, run_dir):
    """The one test on the real shim: the harness's own tree, served by `serve_checkout.py`'s
    offline listing, gives the tool rows the in-process app does (same hash), so a snapshot from
    either describes the same tools."""
    from benchmark.k2val.app import build_app
    from test.unit.k2val.conftest import TOKEN_LOCAL
    from test.unit.k2val.fakefed import LOCAL_HOST

    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", LOCAL_HOST)
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", TOKEN_LOCAL)
    own = sut.ServerUnderTest(
        ServerConf(str(ROOT), sys.executable),
        sut.CheckoutFacts(str(ROOT), "o" * 40, False, own=True),
        {},
    )
    mine, theirs = run_dir / "mine", run_dir / "theirs"
    mine.mkdir(), theirs.mkdir()

    await _tools_snapshot(build_app(), cfg, mine, harness=HARNESS)
    await _tools_snapshot(build_app(), cfg, theirs, server=own, harness=HARNESS)

    a, b = read(mine / "tools_snapshot.json"), read(theirs / "tools_snapshot.json")
    assert b["source"]["kind"] == "server_under_test" and b["tools"]
    assert a["tools"] == b["tools"] and a["sha256"] == b["sha256"]


# --- a resume compares like with like ------------------------------------------------------------


def old_snapshot(path: Path, cfg, description: str, **extra) -> None:
    """A snapshot as the harness wrote it before the source was recorded: in-process, whatever
    server the run used."""
    import hashlib

    rows = {n: {"description": description, "parameters": {}} for n in sorted(cfg.tools_k2)}
    digest = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    path.write_text(json.dumps({"sha256": digest, "tools": rows, **extra}), encoding="utf-8")


@pytest.mark.asyncio
@pytest.mark.parametrize("same_tools", [False, True])
async def test_a_resume_on_a_checkout_does_not_call_the_harnesss_earlier_snapshot_a_difference(
    cfg, app, served, run_dir, capsys, same_tools
) -> None:
    """An earlier snapshot without a source was written from the harness's in-process server
    (the only source there was). The resume says so, leaves the file as it is and writes the
    server's snapshot beside it, whether or not the two lists happen to be equal."""
    old_snapshot(run_dir / "tools_snapshot.json", cfg, "the checkout's words")
    before = (run_dir / "tools_snapshot.json").read_text()
    served.description = "the checkout's words" if same_tools else "newer words"

    await _tools_snapshot(app, cfg, run_dir, resumed=True, server=checkout(), harness=HARNESS)

    out = capsys.readouterr().out
    assert "differ" not in out and "WARNING" not in out
    assert "harness" in out and "in-process" in out and THE_SERVER[:12] in out
    assert (run_dir / "tools_snapshot.json").read_text() == before
    (name,) = beside(run_dir)
    assert name.startswith("tools_snapshot.corrected-") and name in out
    corrected = read(run_dir / name)
    assert corrected["source"]["commit"] == THE_SERVER
    assert {r["description"] for r in corrected["tools"].values()} == {served.description}


@pytest.mark.asyncio
async def test_a_resume_after_the_corrected_snapshot_is_written_is_silent(
    cfg, app, served, run_dir, capsys
) -> None:
    old_snapshot(run_dir / "tools_snapshot.json", cfg, "older harness words")
    await _tools_snapshot(app, cfg, run_dir, resumed=True, server=checkout(), harness=HARNESS)
    capsys.readouterr()
    written = beside(run_dir)

    await _tools_snapshot(app, cfg, run_dir, resumed=True, server=checkout(), harness=HARNESS)

    assert capsys.readouterr().out == "" and beside(run_dir) == written


@pytest.mark.asyncio
async def test_a_resume_on_the_same_server_with_other_tools_still_warns(
    cfg, app, served, run_dir, capsys
) -> None:
    await _tools_snapshot(app, cfg, run_dir, server=checkout(), harness=HARNESS)
    first = (run_dir / "tools_snapshot.json").read_text()
    await _tools_snapshot(app, cfg, run_dir, resumed=True, server=checkout(), harness=HARNESS)
    assert capsys.readouterr().out == "" and beside(run_dir) == []

    served.description = "reworded since"
    await _tools_snapshot(app, cfg, run_dir, resumed=True, server=checkout(), harness=HARNESS)

    out = capsys.readouterr().out
    assert "WARNING" in out and "differ" in out
    assert (run_dir / "tools_snapshot.json").read_text() == first
    (name,) = beside(run_dir)
    assert name.startswith("tools_snapshot.resumed-")


@pytest.mark.asyncio
async def test_a_resume_in_process_after_a_checkout_run_names_both_sources(
    cfg, app, served, run_dir, capsys
) -> None:
    await _tools_snapshot(app, cfg, run_dir, server=checkout(), harness=HARNESS)

    await _tools_snapshot(app, cfg, run_dir, resumed=True, harness=HARNESS)

    out = capsys.readouterr().out
    assert "differ" not in out and THE_SERVER[:12] in out and "in-process" in out
    (name,) = beside(run_dir)
    assert read(run_dir / name)["source"]["kind"] == "in_process"


@pytest.mark.asyncio
async def test_a_resume_in_process_with_a_changed_harness_is_what_it_was(
    cfg, app, run_dir, capsys
) -> None:
    """The in-process case keeps its old behaviour: the hash decides, whichever harness commit."""
    await _tools_snapshot(app, cfg, run_dir, harness=HARNESS)
    newer = {"commit": "n" * 40, "dirty": False}
    await _tools_snapshot(app, cfg, run_dir, resumed=True, harness=newer)
    assert capsys.readouterr().out == "" and beside(run_dir) == []

    await _tools_snapshot(
        in_process(cfg, "reworded since"), cfg, run_dir, resumed=True, harness=newer
    )

    assert "differ" in capsys.readouterr().out
    assert [n.startswith("tools_snapshot.resumed-") for n in beside(run_dir)] == [True]


# --- a server that cannot be listed --------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_checkout_that_cannot_be_listed_is_recorded_not_papered_over(
    cfg, app, served, run_dir, capsys
) -> None:
    """The run goes on: a checkout without the panel's tools (PPAM's frozen snapshot has no
    readiness tools) cannot list them, and its trials say so themselves. The snapshot records the
    source and why it holds no tools; it never falls back to the harness's own."""
    served.fail = "offline listing failed: the server lists [], not ['check_readiness']"

    await _tools_snapshot(app, cfg, run_dir, server=checkout(), harness=HARNESS)

    out = capsys.readouterr().out
    assert "WARNING" in out and THE_SERVER[:12] in out and "check_readiness" in out
    snapshot = read(run_dir / "tools_snapshot.json")
    assert snapshot["tools"] == {} and snapshot["sha256"] is None
    assert snapshot["source"]["commit"] == THE_SERVER
    assert "check_readiness" in snapshot["error"]
    assert app.listed == []

    # a resume that fails the same way has nothing new to record
    await _tools_snapshot(app, cfg, run_dir, resumed=True, server=checkout(), harness=HARNESS)
    assert "differ" not in capsys.readouterr().out and beside(run_dir) == []


@pytest.mark.asyncio
async def test_a_checkout_listed_after_an_earlier_failure_writes_its_snapshot_beside(
    cfg, app, served, run_dir, capsys
) -> None:
    served.fail = "offline listing failed"
    await _tools_snapshot(app, cfg, run_dir, server=checkout(), harness=HARNESS)
    served.fail = None
    capsys.readouterr()

    await _tools_snapshot(app, cfg, run_dir, resumed=True, server=checkout(), harness=HARNESS)

    (name,) = beside(run_dir)
    assert read(run_dir / name)["tools"]
    assert read(run_dir / "tools_snapshot.json")["tools"] == {}
