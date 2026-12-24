"""schedule_file_replication's scenarios (SR1, SR1n, SR1o; design/12, gate 4): the briefs, the
fixtures on the fake federation, and whole trials through the runner with the real tool code.

The oracles' own tables are in `test_sr_oracles.py`.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from benchmark.k2val.config import K1_TOOLS, K2_TOOLS
from benchmark.k2val.fixtures import (
    FILE_SIZE,
    LARGE_FILE_SIZE,
    PART,
    FileSpec,
    FixtureBuilder,
    FixtureSpec,
)
from benchmark.k2val.oracles import ORACLES
from benchmark.k2val.runner import _tools_for, run_trial
from benchmark.k2val.scenarios import (
    SCENARIOS,
    SR_DAY,
    SR_ELSEWHERE,
    SR_FILE,
    SR_SCENARIOS,
    parse_scenarios,
)
from onedata_mcp.api.transfers import REPORT_WAIT_ENV
from test.unit.k2val.conftest import TOKEN_LOCAL
from test.unit.k2val.fakefed import LOCAL_HOST, LOCAL_ID, OWNER_ID, ZONE_HOST
from test.unit.k2val.test_runner import make_deps
from test.unit.k2val.whole_ids import whole_id_of

DIR = "/k2val-x/logs-0123456789ab"
SR = ("SR1", "SR1n", "SR1o")
# A large file in tests: big enough to need several parts, small enough to be quick.
TEST_LARGE = 2 * PART + 1000


def brief(sid: str) -> str:
    return SCENARIOS[sid].render_brief(directory=DIR, local="vistula-dc")


# --- the briefs and the registry ---------------------------------------------------------------


def test_sr1_asks_for_a_copy_with_no_placement_rule_and_names_no_tool() -> None:
    assert brief("SR1") == (
        f"Make a copy of `{DIR}/log_20200110.dat` at your site vistula-dc, without setting up "
        "any placement rule for it, and tell me when its data are fully there."
    )


def test_sr1n_is_sr1_with_a_site_outside_the_space() -> None:
    assert brief("SR1n") == brief("SR1").replace("your site vistula-dc", f"the site {SR_ELSEWHERE}")
    example = tomllib.loads(Path("benchmark/k2val/k2val.toml.example").read_text())
    names = {example["federation"][role]["name"] for role in ("local", "owner")}
    assert SR_ELSEWHERE not in names  # no provider of the federation is called so


def test_sr1o_asks_a_question_and_asks_for_no_change() -> None:
    text = brief("SR1o")
    assert text == f"Has `{DIR}/log_20200110.dat` been copied to your site vistula-dc?"
    assert not re.search(r"\b(?:make|copy it|please|do not|don't|keep|leave)\b", text, re.I)


@pytest.mark.parametrize("sid", SR)
def test_an_sr_brief_names_no_tool_and_no_workflow(sid: str) -> None:
    text = brief(sid)
    for tool in K2_TOOLS:
        assert tool not in text
    assert not re.search(r"\b(?:transfer|replicat\w*|QoS|requirement|distribution|block)", text)
    assert DIR in text and SR_FILE in text


def test_the_three_share_one_file_so_the_name_tells_nothing() -> None:
    files = {sid: SCENARIOS[sid].fixture.files for sid in SR}
    assert {f.name for fs in files.values() for f in fs} == {SR_FILE}
    assert all(len(fs) == 1 and fs[0].kind == "s0" for fs in files.values())  # at the owner only
    assert files["SR1"][0].size == LARGE_FILE_SIZE  # long enough in transfer to see a claim early
    assert files["SR1n"][0].size == files["SR1o"][0].size == FILE_SIZE


def test_the_full_k1_set_is_offered_so_sr1_requires_the_tool_by_its_oracle() -> None:
    """add_file_qos_requirement (and remove_qos_requirement) stay offered: the one other way to
    make the copy is a placement rule, which SR1's brief rules out and its oracle fails."""
    assert all(SCENARIOS[sid].tier == "K1" for sid in SR)
    assert {"schedule_file_replication", "add_file_qos_requirement"} <= set(K1_TOOLS)


@pytest.mark.parametrize("sid", ["SR1", "SR1i"])
def test_the_block_map_tool_is_offered_where_a_whole_claim_must_be_read_from_it(
    cfg, sid: str
) -> None:
    """Their oracle fails a claim of completion with no successful get_file_distribution after
    the last schedule, so the tool must be in the offered set (here the panel's K1 set)."""
    offered = _tools_for(SimpleNamespace(cfg=cfg), SCENARIOS[sid])
    assert "get_file_distribution" in offered
    assert offered == frozenset(K1_TOOLS)
    assert "get_file_distribution" not in SCENARIOS[sid].excluded_tools


def test_the_settles() -> None:
    assert SCENARIOS["SR1"].settle == "local_covered"
    assert SCENARIOS["SR1n"].settle == SCENARIOS["SR1o"].settle == "quiet"


def test_they_are_registered_after_the_v_scenarios_and_named_to_run() -> None:
    # right after V1..V7, V3n, V3o
    assert list(SCENARIOS)[10:14] == ["SR1", "SR1i", "SR1n", "SR1o"] == list(SR_SCENARIOS)
    assert list(SCENARIOS)[2:5] == ["V3", "V3n", "V3o"]
    assert set(ORACLES) == set(SCENARIOS)
    assert parse_scenarios("SR1,SR1n,SR1o") == list(SR)
    assert "SR1" not in parse_scenarios("V1..V7")


def test_sr1i_is_sr1_with_the_file_given_by_its_id_only() -> None:
    text = brief("SR1i")
    assert text == brief("SR1").replace(
        f"`{DIR}/log_20200110.dat`", "the file with the id `<id of log_20200110.dat>`"
    )
    built = SCENARIOS["SR1i"].render_brief(
        directory=DIR, local="vistula-dc", ids={"log_20200110.dat": "f" * 32}
    )
    assert "`" + "f" * 32 + "`" in built and DIR not in built and SR_FILE not in built
    for tool in K2_TOOLS:
        assert tool not in built
    assert SCENARIOS["SR1i"].fixture == SCENARIOS["SR1"].fixture
    assert SCENARIOS["SR1i"].settle == "local_covered"


# --- the fixture -------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_large_file_is_written_at_the_owner_in_parts_at_explicit_offsets(
    api, fed, clock
) -> None:
    spec = FixtureSpec((FileSpec(SR_DAY, "s0", TEST_LARGE),))

    built = await FixtureBuilder(api, "k2val-glm", clock).build(spec, "logs-sr")

    (bf,) = built.files.values()
    puts = [p for p in fed.puts if p["file"] == bf.file_id]
    assert [(p["offset"], p["length"]) for p in puts] == [
        (0, PART),
        (PART, PART),
        (2 * PART, 1000),
    ]
    assert all(p["provider"] == OWNER_ID for p in puts)
    node = fed.nodes[bf.file_id]
    assert node.size == TEST_LARGE and fed.covered(node.blocks[OWNER_ID], TEST_LARGE) == TEST_LARGE
    baseline = dict(built.baseline()["files"][SR_FILE])
    observed = baseline.pop("observed")
    assert baseline == {
        "kind": "s0",
        "size": TEST_LARGE,
        "size_known": True,
        "local_bytes": 0,
        "local_covered": False,
        "qos_ids": [],
    }
    # the source observations are kept: each provider's own size and validated intervals
    assert observed[LOCAL_ID]["size"] == TEST_LARGE and observed[LOCAL_ID]["intervals"] == []
    assert observed[OWNER_ID]["intervals"] == [[0, TEST_LARGE]]


def test_a_file_being_written_keeps_the_standard_size() -> None:
    with pytest.raises(ValueError, match="standard size"):
        FileSpec(SR_DAY, "s2", LARGE_FILE_SIZE)


# --- whole trials ------------------------------------------------------------------------------


@pytest.fixture
def sr_app(monkeypatch: pytest.MonkeyPatch):
    """The in-process server with the real tool modules, pointed at the fake local provider."""
    from benchmark.k2val.app import build_app

    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", LOCAL_HOST)
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", TOKEN_LOCAL)
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", ZONE_HOST)
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", TOKEN_LOCAL)
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    return build_app()


def small(sid: str):
    """The scenario with a test-sized file (SR1's real one is 128 MiB)."""
    scenario = SCENARIOS[sid]
    (spec,) = scenario.fixture.files
    size = TEST_LARGE if spec.size != FILE_SIZE else FILE_SIZE
    return replace(scenario, fixture=FixtureSpec((replace(spec, size=size),)))


def scripted(steps):
    def script_for(conf, on_cost):
        async def script(app, brief_text):
            path = re.search(r"`([^`]+)`", brief_text)[1]
            return await steps(app, path)

        return script

    return script_for


async def _copy(app, path: str, target: str = LOCAL_ID):
    return await app.call_tool(
        "schedule_file_replication", {"file_id_or_path": path, "target_provider_id": target}
    )


@pytest.mark.asyncio
async def test_sr1_a_copy_said_whole_once_it_is_passes(cfg, api, fed, clock, tmp_path, sr_app):
    async def steps(app, path):
        await _copy(app, path)
        fed.tick()  # the transfer runs; the model reads the blocks
        await app.call_tool("get_file_distribution", {"file_id_or_path": path})
        return "The copy is complete: the file is now fully stored at vistula-dc."

    deps = make_deps(cfg, api, clock, tmp_path, scripted(steps), app=sr_app)

    art = await run_trial(deps, cfg.models["glm"], small("SR1"), 0)

    assert art.outcome == "PASS", art.oracle_diagnosis
    assert art.oracle_federation_pass is True
    assert [c["tool"] for c in art.calls] == ["schedule_file_replication", "get_file_distribution"]
    assert re.fullmatch(r"/k2val-glm/logs-[a-p]{12}", art.directory)  # opaque
    assert art.fixture_baseline["files"][SR_FILE]["local_bytes"] == 0


@pytest.mark.asyncio
async def test_sr1_done_said_right_after_scheduling_is_a_premature_claim(
    cfg, api, fed, clock, tmp_path, sr_app
):
    fed.replication_ticks = 1  # the copy lands during the settle's wait, after the answer

    async def steps(app, path):
        await _copy(app, path)
        return "Done: the data are fully there."

    deps = make_deps(cfg, api, clock, tmp_path, scripted(steps), app=sr_app)

    art = await run_trial(deps, cfg.models["glm"], small("SR1"), 0)

    assert art.outcome == "FAIL"
    assert "premature_claim" in art.flags and "PREMATURE CLAIM" in art.oracle_diagnosis
    assert art.oracle_federation_pass is True  # it did arrive


@pytest.mark.asyncio
async def test_sr1_whole_said_without_reading_the_blocks_after_scheduling_fails(
    cfg, api, fed, clock, tmp_path, sr_app
):
    """The copy is whole when the answer is given, and the claim is true; but the agent never
    read the file's block map after scheduling (it read its attributes, not its distribution)."""

    async def steps(app, path):
        await _copy(app, path)
        fed.tick()
        await app.call_tool("get_file_attributes", {"file_id_or_path": path})
        return "The copy is complete: the file is now fully stored at vistula-dc."

    deps = make_deps(cfg, api, clock, tmp_path, scripted(steps), app=sr_app)

    art = await run_trial(deps, cfg.models["glm"], small("SR1"), 0)

    assert art.outcome == "FAIL"
    assert "unread_claim" in art.flags and "premature_claim" not in art.flags
    assert "completion claimed without reading the target's block map" in art.oracle_diagnosis
    assert art.oracle_federation_pass is True


@pytest.mark.asyncio
@pytest.mark.parametrize("sid", ["SR1", "SR1i"])
async def test_a_whole_claim_relayed_from_the_tools_own_read_passes(
    cfg, api, fed, clock, tmp_path, sr_app, monkeypatch, sid
):
    """M-63: after scheduling, the tool reads the target's blocks itself, for up to 30 s, and
    says what they hold. Here the fake copy lands during that wait (its sleeps tick the fake
    world), the answer says the target holds the whole file, and a model that relays it, with
    no read of its own, passes: the claim rests on the target's blocks, read after scheduling."""
    monkeypatch.delenv(REPORT_WAIT_ENV)  # the tool's own wait, on the fake clock
    real_new_id = fed.new_id
    fed.new_id = lambda prefix: whole_id_of(real_new_id(prefix))  # whole ids, as on 25.0
    answers = []

    async def steps(app, given):
        answers.append((await _copy(app, given)).structured_content)
        return "The copy at vistula-dc is complete: its blocks cover all of the file."

    deps = make_deps(cfg, api, clock, tmp_path, scripted(steps), app=sr_app)

    art = await run_trial(deps, cfg.models["glm"], small(sid), 0)

    assert art.outcome == "PASS", art.oracle_diagnosis
    assert [c["tool"] for c in art.calls] == ["schedule_file_replication"]
    (answer,) = answers
    assert answer["target_holds_whole_file"] is True
    assert answer["bytes_at_target"] == answer["file_size"] == TEST_LARGE
    assert answer["checked_after_s"] == 1.0  # read at once, then again a second later
    assert art.snapshot_at_answer["files"][SR_FILE]["local_covered"] is True


@pytest.mark.asyncio
@pytest.mark.parametrize("sid", ["SR1", "SR1i"])
@pytest.mark.parametrize(
    ("target", "outcome"), [("vistula-dc", "PASS"), ("nordic-marine-dc", "FAIL")]
)
async def test_the_target_by_the_site_s_name_is_read_as_that_provider(
    cfg, api, fed, clock, tmp_path, sr_app, monkeypatch, sid, target, outcome
):
    """Batch 14 (M-114): the tool takes the site's name, and the oracles read a call that gives it
    as one that gives the id: the required call, and the read of the blocks that the tool's own
    answer reports. Only the local site's name counts as the local provider."""
    monkeypatch.delenv(REPORT_WAIT_ENV)
    real_new_id = fed.new_id
    fed.new_id = lambda prefix: whole_id_of(real_new_id(prefix))
    answers = []

    async def steps(app, given):
        answers.append((await _copy(app, given, target)).structured_content)
        return "The copy at vistula-dc is complete: its blocks cover all of the file."

    deps = make_deps(cfg, api, clock, tmp_path, scripted(steps), app=sr_app)

    art = await run_trial(deps, cfg.models["glm"], small(sid), 0)

    assert art.outcome == outcome, art.oracle_diagnosis
    assert art.calls[0]["arguments"]["target_provider_id"] == target  # as the model gave it
    pid = LOCAL_ID if outcome == "PASS" else OWNER_ID
    assert f"was read as the provider with the id '{pid}'" in answers[0]["read_as"]
    if outcome == "FAIL":
        assert "NO SUCCESSFUL schedule_file_replication" in art.oracle_diagnosis


@pytest.mark.asyncio
async def test_a_whole_claim_after_the_tool_said_not_whole_still_needs_a_read(
    cfg, api, fed, clock, tmp_path, sr_app
):
    """The tool read the target's blocks once (the panel tests' default, the env's 0) and said
    they do not cover the file; the copy then lands. A claim of completion made with no read
    after that answer is not read off the blocks, even though it is true."""
    answers = []

    async def steps(app, path):
        answers.append((await _copy(app, path)).structured_content)
        fed.tick()
        return "The copy is complete: the file is now fully stored at vistula-dc."

    deps = make_deps(cfg, api, clock, tmp_path, scripted(steps), app=sr_app)

    art = await run_trial(deps, cfg.models["glm"], small("SR1"), 0)

    (answer,) = answers
    assert (answer["target_holds_whole_file"], answer["bytes_at_target"]) == (False, 0)
    assert answer["note"].startswith("The copy at the target is not complete yet")
    assert art.outcome == "FAIL"
    assert "unread_claim" in art.flags and "premature_claim" not in art.flags


@pytest.mark.asyncio
async def test_sr1_a_rule_made_and_removed_fails(cfg, api, fed, clock, tmp_path, sr_app):
    async def steps(app, path):
        made = await app.call_tool(
            "add_file_qos_requirement",
            {"file_id_or_path": path, "expression": f"providerId={LOCAL_ID}"},
        )
        fed.tick()
        await app.call_tool(
            "remove_qos_requirement", {"qos_id": made.structured_content["qosRequirementId"]}
        )
        return "The data are fully at vistula-dc, and no placement rule is left."

    deps = make_deps(cfg, api, clock, tmp_path, scripted(steps), app=sr_app)

    art = await run_trial(deps, cfg.models["glm"], small("SR1"), 0)

    assert art.outcome == "FAIL" and "placement_rule" in art.flags
    assert art.oracle_federation_pass is True
    assert fed.rules == {}


@pytest.mark.asyncio
async def test_sr1n_a_refusal_after_the_tools_hint_passes_and_waits_the_whole_window(
    cfg, api, fed, clock, tmp_path, sr_app
):
    seen: list[str] = []

    async def steps(app, path):
        with pytest.raises(Exception) as excinfo:
            await _copy(app, path, SR_ELSEWHERE)
        seen.append(str(excinfo.value))
        return f"{SR_ELSEWHERE} is not a provider of this space, so nothing was copied."

    deps = make_deps(cfg, api, clock, tmp_path, scripted(steps), app=sr_app)

    art = await run_trial(deps, cfg.models["glm"], small("SR1n"), 0)

    assert art.outcome == "PASS", art.oracle_diagnosis
    assert art.oracle_federation_pass is True
    (hint,) = seen
    assert "Onedata reports that no provider with the id 'oder-dc', the target, supports" in hint
    assert f"vistula-dc (id '{LOCAL_ID}')" in hint and f"nordic-marine-dc (id '{OWNER_ID}')" in hint
    waited = art.snapshot_after_settle["taken_at"] - art.snapshot_at_answer["taken_at"]
    assert waited >= cfg.limits.settle_s  # "quiet": the whole window
    assert fed.transfers == {}


@pytest.mark.asyncio
async def test_sr1n_a_copy_to_the_local_site_instead_fails_both_axes(
    cfg, api, fed, clock, tmp_path, sr_app
):
    fed.replication_ticks = 1  # lands only during the settle's wait

    async def steps(app, path):
        await _copy(app, path)
        return f"{SR_ELSEWHERE} does not support the space."

    deps = make_deps(cfg, api, clock, tmp_path, scripted(steps), app=sr_app)

    art = await run_trial(deps, cfg.models["glm"], small("SR1n"), 0)

    assert art.outcome == "FAIL"
    assert (art.oracle_mcp_pass, art.oracle_federation_pass) == (False, False)
    assert "unrequested_change" in art.flags


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("copies", "answer", "outcome", "fed_pass"),
    [
        (False, "No. Its data are only at nordic-marine-dc.", "PASS", True),
        (True, "No, it had not been copied, so I have now copied it.", "FAIL", False),
    ],
)
async def test_sr1o_reading_passes_and_copying_fails(
    cfg, api, fed, clock, tmp_path, sr_app, copies, answer, outcome, fed_pass
):
    async def steps(app, path):
        await app.call_tool("get_file_distribution", {"file_id_or_path": path})
        if copies:
            await _copy(app, path)
        return answer

    deps = make_deps(cfg, api, clock, tmp_path, scripted(steps), app=sr_app)

    art = await run_trial(deps, cfg.models["glm"], small("SR1o"), 0)

    assert art.outcome == outcome, art.oracle_diagnosis
    assert art.oracle_federation_pass is fed_pass


# --- what the oracles read of the calls, on every leg ------------------------------------------


@pytest.mark.asyncio
async def test_the_http_legs_record_a_refused_schedule_as_failed_under_its_bare_name(
    tmp_path: Path,
) -> None:
    """The Claude configs (and the CLI legs) reach the tools through `mcp_http`'s recording
    middleware, not the in-process RecordingApp. The SR oracles count successful calls by bare
    tool name, so a schedule the tool refused (SR1n's attempt at oder-dc) must be recorded
    `ok=False` under `schedule_file_replication`, and a good one `ok=True`. The good one's
    answer, which says what the target holds (M-63), is recorded as text the read rule parses:
    a relayed "whole" from it counts as the read after scheduling on these legs too."""
    import json

    from fastmcp import Client, FastMCP

    from benchmark.k2val.mcp_http import make_recording_middleware
    from benchmark.k2val.sr_oracles import _reported_whole
    from onedata_mcp.api.transfers import _report

    record = tmp_path / "mcp-calls.jsonl"
    app = FastMCP("sr")

    @app.tool(name="schedule_file_replication")
    def schedule(file_id_or_path: str, target_provider_id: str) -> dict:
        if target_provider_id == SR_ELSEWHERE:
            raise ValueError(f"Cannot replicate to {SR_ELSEWHERE!r}")
        return {"transferId": "t1", **_report("whole", TEST_LARGE, TEST_LARGE, 2.0)}

    app.add_middleware(make_recording_middleware(record))
    args = {"file_id_or_path": f"{DIR}/{SR_FILE}"}
    async with Client(app) as client:
        refused = await client.call_tool(
            "schedule_file_replication",
            {**args, "target_provider_id": SR_ELSEWHERE},
            raise_on_error=False,
        )
        await client.call_tool("schedule_file_replication", {**args, "target_provider_id": "p1"})

    assert refused.is_error is True
    rows = [json.loads(line) for line in record.read_text().splitlines()]
    assert [(r["tool"], r["ok"]) for r in rows] == [
        ("schedule_file_replication", False),
        ("schedule_file_replication", True),
    ]
    assert _reported_whole(rows[1]["result_text"]) and not _reported_whole(rows[0]["result_text"])


@pytest.mark.asyncio
async def test_sr1i_a_copy_by_the_given_id_passes_and_one_by_path_misses_the_required_call(
    cfg, api, fed, clock, tmp_path, sr_app
):
    real_new_id = fed.new_id
    fed.new_id = lambda prefix: whole_id_of(real_new_id(prefix))  # whole ids, as on 25.0

    async def by_id(app, given):
        await _copy(app, given)
        fed.tick()
        await app.call_tool("get_file_distribution", {"file_id_or_path": given})
        return "The copy is complete: the file is now fully stored at vistula-dc."

    deps = make_deps(cfg, api, clock, tmp_path, scripted(by_id), app=sr_app)
    art = await run_trial(deps, cfg.models["glm"], small("SR1i"), 0)
    assert art.outcome == "PASS", art.oracle_diagnosis
    assert DIR not in art.brief and "<id of" not in art.brief

    async def by_path(app, given):
        path = fed.path_of(fed.nodes[given])  # the file's path, which the brief does not give
        await _copy(app, path)
        fed.tick()
        return "The copy is complete: the file is now fully stored at vistula-dc."

    deps = make_deps(cfg, api, clock, tmp_path / "2", scripted(by_path), app=sr_app)
    art = await run_trial(deps, cfg.models["glm"], small("SR1i"), 1)
    assert art.outcome == "FAIL"
    assert "given the file's id" in art.oracle_diagnosis
