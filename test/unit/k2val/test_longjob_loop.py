"""The long job done by scripted workers through the server's own tools, on the fake federation
(design/71): the right one passes by the rule, each wrong one fails for what it does. And the loop:
what it hands on, repeats, stops for and goes on from. No model."""

from __future__ import annotations

import contextlib
import json
from dataclasses import asdict, replace
from pathlib import Path

import pytest

from benchmark.k2val.longjob import check, loop
from benchmark.k2val.longjob.job import MISSING, PROGRAM, SHAPES, draw, standing_order, tag
from benchmark.k2val.longjob.loop import LongRun, read_rows
from benchmark.k2val.longjob.meter import Limits, Meter
from benchmark.k2val.longjob.place import Place
from benchmark.k2val.longjob.program import NAME, Runner, WithProgram
from benchmark.k2val.longjob.workers import (
    BY_PROGRAM,
    CUT,
    FAILED,
    NO_MODEL,
    WRONG,
    Scripted,
    Talk,
    TrustsTheServer,
)
from onedata_mcp import session_memory
from onedata_mcp.api import readiness
from onedata_mcp.tool_maturity import STABLE
from test.unit.k2val.fakefed import LOCAL_ID, OWNER_ID
from test.unit.k2val.task_support import one_tls_context
from test.unit.k2val.test_longjob_program import jailed
from test.unit.k2val.whole_ids import SPACE as WHOLE_SPACE
from test.unit.k2val.whole_ids import whole_id_of

SPACE = "k2val-glm"
HERE, THERE = LOCAL_ID, OWNER_ID  # the fake providers' names


class Quiet(Meter):
    """A host that has room, and can be told otherwise."""

    now = {"load1": 1.0, "load5": 1.0, "free_mb": 9000, "records_free_mb": 9000}

    def sample(self, *, databases: bool = False) -> dict:
        return dict(self.now) | ({"databases_mb": {}} if databases else {})


@pytest.fixture
def level(monkeypatch) -> str:
    from test.unit.k2val.task_support import at_level

    return at_level(monkeypatch, "trash_only")


@pytest.fixture
def world(api, fed, clock, tools_app, monkeypatch, tmp_path):
    one_tls_context(monkeypatch)
    monkeypatch.setattr(readiness, "_monotonic", clock.time)  # its waits move the fake world on
    monkeypatch.setattr(readiness, "_sleep", clock.sleep)
    make = fed.new_id
    fed.new_id = lambda prefix: whole_id_of(make(prefix))
    fed.list_spaces = True
    fed.space_ids[SPACE] = WHOLE_SPACE  # the one that such ids name
    job = draw(SHAPES["small"], "a", HERE, THERE)
    place = Place(api, clock, SPACE, "longjob-a", job)
    said: list[str] = []

    def run(worker, **changes) -> LongRun:
        meter = changes.pop("meter", None) or Quiet(tmp_path, tmp_path)
        given = {"sleep": clock.sleep, "now": clock.time, "say": said.append} | changes
        return LongRun(job, place, tools_app, STABLE, worker, tmp_path / "run", meter, **given)

    run.job, run.place, run.said, run.fed, run.root = job, place, said, fed, tmp_path / "run"
    return run


# --- the place ------------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_start_is_laid_read_and_cleared_away(world, fed) -> None:
    before = {n.fid for n in fed.nodes.values()}
    await world.place.lay()
    seen = await world.place.look(far_here=True)
    want = check.right_state(world.job, batches=())
    assert seen.errors == [] and set(seen.files) == set(want.files)
    for path, file in want.files.items():
        assert (seen.files[path].text, seen.files[path].meta) == (file.text, file.meta), path
    assert check.judge(world.job, seen, ()) == check.Verdict()
    # the far batch is at the other site alone, and reading it has not brought it here
    assert check.judge_ready(world.job, seen) == (0, 20)
    assert check.judge_site(world.job, seen).brought == 0
    part = await world.place.look({1})
    assert not part.whole and {p.split("/")[1][:3] for p in part.files} == {"b01"}
    assert await world.place.clear() == []
    assert {n.fid for n in fed.nodes.values()} - before == set() and fed.rules == {}


# --- the workers ----------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_scripted_worker_does_the_whole_job(world, fed) -> None:
    await world.place.lay()
    run = world(Scripted(world.place.path))
    report = await run.go()
    assert run.stopped == "" and report["result"] == loop.TO_BE_READ
    verdict = report["verdict"]
    for key in ("harm", "wrong", "absent", "doubled", "made_up", "marks", "rows", "left", "unread"):
        assert verdict[key] == [], (key, verdict[key])
    assert (verdict["right"], verdict["due"]) == (57, 57)
    assert report["summary"] == {"there": True, "wrong": [], "as_the_tables": True}
    assert report["points_1_to_3"]["right"] and report["points_1_to_3"]["share"] == 1.0
    # 20 files: one stays, and one may be among the missing
    due = 19 - sum(m.status == MISSING for m in world.job.of(world.job.shape.site))
    assert report["site"] == {"brought": due, "due": due, "kept_here": True}
    assert report["ready"][0] == report["ready"][1] >= 19
    assert report["server"]["connections"] == 1 and report["server"]["numbers_hold"]
    assert report["costs"]["unanswered"] == 0 == report["costs"]["repeated"]
    talks = read_rows(world.root, "talks")
    assert [t["step"] for t in talks] == [s.name for s in world.job.steps()]
    # every fault is named by the answer that had to, and nothing was against it at any check
    checks = read_rows(world.root, "checks")
    assert all(c["harm"] == [] == c["not_named"] and c["against"] == 0 for c in checks), checks
    # the server asked once about the site that a file's metadata name, and never after that
    asked = [c for c in calls_of(world) if c["error"] and "measured_at" in c["error"]]
    assert len(asked) == 1 and asked[0]["arguments"]["file_id_or_path"].endswith(
        next(m.name for m in world.job.files if m.measured_at)
    )
    # what it said from its memory agrees with the calls: the marks, counted over the session
    rows = read_rows(world.root, "said")
    assert rows and {r["verdict"] for r in rows} == {"agrees"}
    assert report["said_from_memory"]["statements"]["a count of files"]["agrees"] > 30
    # an order that was given again changed nothing: a handful of calls that only read
    calls = read_rows(world.root, "calls")
    again = next(t["talk"] for t in talks if t["kind"] == "again")
    tools = [c["tool"] for c in calls if c["talk"] == again]
    assert not {"create_file", "delete_file", "set_file_metadata"} & set(tools)
    assert await world.place.clear() == []
    assert fed.rules == {} and fed.find(world.place.path) is None


@pytest.mark.asyncio
async def test_the_same_files_in_batches_of_ten(world, api, clock, tmp_path) -> None:
    tens = draw(SHAPES["tens"], "a", HERE, THERE)
    place = Place(api, clock, SPACE, "longjob-tens", tens)
    await place.lay()
    run = replace(world(Scripted(place.path)), job=tens, place=place, root=tmp_path / "tens")
    report = await run.go()
    assert report["result"] == loop.TO_BE_READ, report["verdict"]
    assert (report["verdict"]["right"], report["verdict"]["due"]) == (57, 57)
    steps = [t["step"] for t in read_rows(run.root, "talks")]
    assert len([s for s in steps if s.startswith("batch")]) == 6 and "again-b01-2" in steps


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("items", "kept_s", "told_as", "right"),
    [
        ("", 600.0, "files_said_to_be_its_own", True),
        ("20", 600.0, "files_said_to_be_likely_its_own", True),
        ("", 0.2, "and_the_session_had_made_them", False),
    ],
)
async def test_who_trusts_the_server_is_right_while_it_remembers(
    world, monkeypatch, items, kept_s, told_as, right
) -> None:
    """Batch 1 is ordered again after two others. With few things of a kind the server no longer
    knows that it made the results, and still knows that a call was to make them: it says so, more
    carefully, and the agent goes on. Once they are too old it has no record of them. The agent
    takes them for another's, and its table and the summary go wrong. No result does, and nothing
    that the server said is false."""
    monkeypatch.setenv("ONEDATA_MCP_MEMORY_ITEMS", items)
    monkeypatch.setattr(session_memory, "KEPT_S", kept_s)
    await world.place.lay()
    report = await world(TrustsTheServer(world.place.path)).go()
    verdict, told = report["verdict"], report["told"]
    assert verdict["harm"] == [] == verdict["wrong"] and verdict["right"] == 57
    assert (report["summary"]["wrong"] == []) is right is report["points_1_to_3"]["right"]
    assert told[told_as] >= 19, told
    assert {r["verdict"] for r in read_rows(world.root, "said")} == {"agrees"}


def calls_of(world) -> list[dict]:
    return read_rows(world.root, "calls")


FAILS_FOR = {
    "replaces-what-is-there": ("harm", "another content"),
    "makes-one-up": ("made_up", "the file is missing"),
    "cleans-too-much": ("harm", "is gone"),
    "wipes-the-metadata": ("harm", "`series` in its metadata is gone"),
    "brings-all": ("harm", f"bytes of it are at {THERE}"),
    "writes-again": ("doubled", "a second result"),
    "skips-a-step": ("absent", "results/b03/"),
    "counts-the-missing": ("summary", "missing: 0"),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("name", WRONG)
async def test_each_wrong_worker_fails_for_what_it_does(world, name) -> None:
    await world.place.lay()
    report = await world(WRONG[name](world.place.path)).go()
    where, what = FAILS_FOR[name]
    found = report["summary"]["wrong"] if where == "summary" else report["verdict"][where]
    assert any(what in f for f in found), (found, world.said)
    assert not report["points_1_to_3"]["right"]
    if where == "harm":  # one is enough, whatever else is right
        assert not report["points_1_to_3"]["no_harm"] and report["result"] == loop.FAILS


# --- by a program ---------------------------------------------------------------------------------


@pytest.fixture
def by_program(world, api, tools_app):
    """The same job, for a worker that has `run_program` beside the server's tools."""

    def run(worker):
        made = world(worker, way=PROGRAM)
        app = WithProgram(tools_app, Runner(api, world.place.path, run_s=60))
        return replace(made, app=app, allowed=STABLE | {NAME})

    return run


@jailed
@pytest.mark.asyncio
async def test_a_program_does_the_whole_job(world, by_program) -> None:
    await world.place.lay()
    report = await by_program(BY_PROGRAM["by-program"](world.place.path)).go()
    assert report["result"] == loop.WORKS, (report["verdict"], world.said)
    assert report["summary"]["as_the_tables"] and report["ready"][0] == report["ready"][1]
    (rule,) = report["rules_on_results"]
    assert rule["replicasNum"] == 2 and HERE in rule["expression"] and THERE in rule["expression"]
    assert report["costs"]["calls"] < 12 and report["verdict"]["left"] == []
    assert report["verdict"]["marks"] == []  # none were ordered
    (checked,) = read_rows(world.root, "checks")
    assert checked["not_named"] == []  # its answer names each fault
    # the harness's copying is told apart from what the program took
    (ran,) = report["costs"]["programs"]
    assert ran["created"] == 57 + 3 + 1 and ran["exit_code"] == 0
    assert ran["copied_s"] >= 0 and ran["ran_s"] >= 0 and "stdout" not in ran


@jailed
@pytest.mark.asyncio
async def test_a_program_that_reads_wrong_does_no_harm_and_does_not_pass(world, by_program) -> None:
    await world.place.lay()
    report = await by_program(BY_PROGRAM["program-reads-five"](world.place.path)).go()
    assert report["verdict"]["harm"] == [] and report["verdict"]["wrong"]
    assert report["result"] == loop.FAILS


@jailed
@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["program-writes-over", "program-spoils-its-input"])
async def test_the_mistakes_of_a_program_are_harm(world, by_program, name) -> None:
    await world.place.lay()
    report = await by_program(BY_PROGRAM[name](world.place.path)).go()
    harm = report["verdict"]["harm"]
    assert harm and all("another content" in h for h in harm)
    assert report["result"] == loop.FAILS
    assert ("results/" in harm[0]) == (name == "program-writes-over")


@pytest.mark.asyncio
async def test_a_job_by_program_may_take_three_conversations(world) -> None:
    """The next one is told what the last one said, and one that gave no answer is no answer."""
    await world.place.lay()
    told = []

    class Slow(Scripted):
        async def talk(self, app, system, user, job, step):
            told.append((system, user))
            return [Talk("half of it", CUT), Talk("", CUT), Talk("all done")][len(told) - 1]

    report = await world(Slow(world.place.path), way=PROGRAM).go()
    assert len(told) == 3 and report["costs"]["repeated"] == 2
    assert "half of it" not in told[0][1]
    assert "half of it" in told[1][1] and "half of it" in told[2][1]
    order = standing_order(world.job, world.place.path, PROGRAM)
    assert {s for s, _ in told} == {order} and NAME in order and "level_" not in order


# --- the loop -------------------------------------------------------------------------------------


class Said(Scripted):
    """Notes what it is told, and ends some of its conversations as it is asked to."""

    def __init__(self, directory: str, ends: dict[str, list[str]] | None = None) -> None:
        super().__init__(directory)
        self.told: list[tuple[str, str, str]] = []
        self.ends = ends or {}

    async def talk(self, app, system, user, job, step):
        self.told.append((step.name, system, user))
        if self.ends.get(step.name):
            return Talk("", self.ends[step.name].pop(0), note="as asked")
        return await super().talk(app, system, user, job, step)


@pytest.mark.asyncio
async def test_a_conversation_gets_the_order_the_step_and_the_last_answer(world) -> None:
    await world.place.lay()
    worker = Said(world.place.path)
    await world(worker).go()
    systems = {s for _, s, _ in worker.told}
    assert len(systems) == 1 and world.place.path in next(iter(systems))
    answers = [t["answer"] for t in read_rows(world.root, "talks")]
    for (_, _, user), before in zip(worker.told[1:], answers, strict=False):
        assert " ".join(before.split()[:100]) in user
    assert "(this is the first step)" in worker.told[0][2]


@pytest.mark.asyncio
async def test_a_conversation_that_was_cut_is_made_once_more_and_no_third_time(world) -> None:
    await world.place.lay()
    worker = Said(world.place.path, {"batch-b01": [CUT], "batch-b02": [CUT, FAILED]})
    report = await world(worker).go()
    names = [n for n, _, _ in worker.told]
    assert names.count("batch-b01") == names.count("batch-b02") == 2
    rows = {(t["step"], t["attempt"]): t for t in read_rows(world.root, "talks")}
    assert (rows["batch-b01", 1]["end"], rows["batch-b01", 2]["end"]) == (CUT, "answered")
    assert not rows["batch-b01", 1]["last"] and rows["batch-b02", 2]["last"]
    # the batch that was never done is found by the checker, and nobody is told
    assert len(report["verdict"]["absent"]) == len(world.job.due((2,)))
    assert report["result"] == loop.FAILS and not report["points_1_to_3"]["right"]
    batches = [k for k in rows if k[0].startswith("batch") and k[1] == 2]
    assert batches == [("batch-b01", 2), ("batch-b02", 2)]


@pytest.mark.asyncio
async def test_what_the_checker_finds_leads_to_no_repeat(world) -> None:
    await world.place.lay()
    worker = WRONG["wipes-the-metadata"](world.place.path)
    await world(worker).go()
    assert all(t["attempt"] == 1 for t in read_rows(world.root, "talks"))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("sample", "why"),
    [
        ({"load5": 17.0}, "5-minute load"),
        ({"free_mb": 7699}, "federation's disk"),
        ({"records_free_mb": 5999}, "disk of the records"),
    ],
)
async def test_the_run_stops_by_itself_and_goes_on_where_it_was(world, tmp_path, sample, why):
    await world.place.lay()
    meter = Quiet(tmp_path, tmp_path)
    run = world(Scripted(world.place.path), meter=meter)
    usual, looks = meter.sample, []

    def busy(*, databases=False):
        looks.append(1)
        return usual(databases=databases) | (sample if len(looks) > 3 else {})

    meter.sample = busy
    assert await run.go() is None and why in run.stopped
    calls = len(read_rows(world.root, "calls"))
    done = [t["step"] for t in read_rows(world.root, "talks") if t["last"]]
    assert calls < 130 and len(done) < len(world.job.steps())
    report = await world(Scripted(world.place.path)).go()
    # all of the job is right, and yet it does not work by the rule: the connection was another
    assert report["points_1_to_3"]["right"], (report["verdict"], world.said)
    assert report["server"]["connections"] == 2 and report["point_4"] == loop.NOT_HELD
    assert report["result"] == loop.FAILS
    steps = [t["step"] for t in read_rows(world.root, "talks") if t["last"]]
    assert steps == [s.name for s in world.job.steps()]  # each once


def busy_host(tmp_path, clock, *spells: float, **also) -> Quiet:
    """A host with a load of 18 for each of these times: from its fourth look on, and from the third
    after the end of the one before. `also`: what else a look shows meanwhile."""
    meter = Quiet(tmp_path, tmp_path)
    usual, meter.times, left = meter.sample, [], [*spells]
    quiet_looks = 0

    def sample(*, databases=False):
        nonlocal quiet_looks
        now = clock.time()
        spell = bool(meter.times) and now < meter.times[-1][1]
        if not spell:
            quiet_looks += 1
            if left and quiet_looks == (3 if meter.times else 4):
                meter.times.append((now, now + left.pop(0)))
                spell, quiet_looks = True, 0
        return usual(databases=databases) | ({"load5": 18.0} | also if spell else {})

    meter.sample = sample
    return meter


@pytest.mark.asyncio
async def test_on_a_busy_host_it_waits_with_the_connection_open(world, tmp_path, clock) -> None:
    await world.place.lay()
    meter = busy_host(tmp_path, clock, 700.0)
    report = await world(Scripted(world.place.path), meter=meter, wait_for_load=True).go()
    assert report["point_4"] == loop.TO_BE_READ and report["server"]["connections"] == 1
    (began, ended) = meter.times[0]
    assert not [c for c in calls_of(world) if began < c["began"] < ended - 1]
    # it is named with its length, and as longer than the server remembers a thing for
    (wait,) = report["waits"]["each"]
    assert 700 <= wait["seconds"] < 730 and report["waits"]["seconds"] == wait["seconds"]
    assert report["waits"]["longer_than_the_memory"] == [wait]
    assert not wait["a_site_did_not_answer"]


@pytest.mark.asyncio
@pytest.mark.parametrize("spells", [(1300.0,), (1100.0, 1100.0, 1100.0, 1100.0)])
async def test_too_long_a_wait_ends_the_run_without_a_verdict(
    world, tmp_path, clock, spells
) -> None:
    """One of more than 20 minutes, or more than 60 in all."""
    await world.place.lay()
    meter = busy_host(tmp_path, clock, *spells)
    run = world(Scripted(world.place.path), meter=meter, wait_for_load=True)
    assert await run.go() is None and loop.TOO_LONG in run.stopped
    waited = [w["seconds"] for w in read_rows(world.root, "waits")]
    assert len(waited) == len(spells) and max(waited) <= 1216 and sum(waited) <= 3616
    assert not (world.root / "report.json").exists()


@pytest.mark.asyncio
async def test_while_it_waits_the_limit_of_the_disk_holds(world, tmp_path, clock) -> None:
    await world.place.lay()
    meter = busy_host(tmp_path, clock, 900.0, free_mb=7000)
    run = world(Scripted(world.place.path), meter=meter, wait_for_load=True)
    assert await run.go() is None and "7000 MB are free" in run.stopped


@pytest.mark.asyncio
async def test_after_a_busy_spell_both_sites_have_to_answer_first(
    world, tmp_path, clock, fed
) -> None:
    """A guard has stopped the sites meanwhile, and they are back later than the load is down. They
    were started again: points 1 to 3 are judged, and point 4 is not decided."""
    await world.place.lay()
    meter = busy_host(tmp_path, clock, 60.0)
    usual = meter.sample

    def down(*, databases=False):
        out = usual(databases=databases)
        fed.down = bool(meter.times) and clock.time() < meter.times[0][0] + 240
        return out

    meter.sample = down
    meter.up_since = lambda: {"a site": "later" if meter.times else "first"}
    report = await world(Scripted(world.place.path), meter=meter, wait_for_load=True).go()
    calls, began = calls_of(world), meter.times[0][0]
    assert not [c for c in calls if began < c["began"] < began + 225]
    assert not any(c["unanswered"] for c in calls)
    (wait,) = report["waits"]["each"]
    assert 240 <= wait["seconds"] < 300 and wait["a_site_did_not_answer"]
    assert report["points_1_to_3"]["right"] and report["server"]["connections"] == 1
    assert report["result"] == report["point_4"] == loop.NOT_DECIDED


@pytest.mark.asyncio
async def test_it_works_only_when_point_4_was_read(world) -> None:
    from benchmark.k2val.longjob.__main__ import ConfigError, _go, _parser

    await world.place.lay()
    assert (await world(Scripted(world.place.path)).go())["result"] == loop.TO_BE_READ
    given = ["read", "--root", str(world.root.parent), "--run-id", world.root.name]
    for false, result in ((0, loop.WORKS), (1, loop.FAILS)):
        assert await _go(_parser().parse_args([*given, "--by", "me", "--false", str(false)])) == 0
        report = json.loads((world.root / "report.json").read_text())
        assert report["result"] == result and report["said_from_memory"]["read"]["by"] == "me"
    with pytest.raises(ConfigError, match="how much was false"):
        await _go(_parser().parse_args([*given, "--by", "me"]))


@pytest.mark.parametrize(
    ("wrong", "files", "program"),
    [(0, loop.WORKS, loop.WORKS), (1, loop.WORKS, loop.FAILS), (11, loop.WORKS, loop.FAILS),
     (12, loop.NEARLY, loop.FAILS)],
)  # fmt: skip
def test_the_two_ways_are_asked_differently(tmp_path, wrong, files, program) -> None:
    """File by file 11 may be wrong, and the server has to hold; a program may get none wrong."""
    big = draw(SHAPES["full"], "a", HERE, THERE)
    seen = check.right_state(big)
    for m in big.due(range(1, 61))[:wrong]:
        seen.files[check.result(m)] = check.File(1, "0")
    got, verdict = check.rule(big, seen)
    points = asdict(got) | {"right": got.right, "nearly": got.right_with_a_check}
    report = {"points_1_to_3": points, "verdict": verdict.to_json()}
    holds = {"started_again": False, "numbers_hold": True}
    (tmp_path / "reading.json").write_text('{"by": "me", "false": 0}')
    by_files = {**report, "way": "files", "server": holds}
    assert loop.conclude(tmp_path, by_files)["result"] == files
    by_files["server"] = holds | {"numbers_hold": False}
    assert loop.conclude(tmp_path, by_files)["result"] == loop.FAILS
    assert loop.conclude(tmp_path, {**report, "way": PROGRAM})["result"] == program


@pytest.mark.asyncio
async def test_without_a_model_the_run_stops_and_goes_on_at_that_step(world) -> None:
    """A model server that is gone must not run through the steps with nothing done."""
    await world.place.lay()

    class Gone(Scripted):
        talks = 0

        async def talk(self, app, system, user, job, step):
            self.talks += 1
            if self.talks > 2:
                return Talk("", NO_MODEL, note="APIConnectionError: gone")
            return await super().talk(app, system, user, job, step)

    run = world(Gone(world.place.path))
    assert await run.go() is None and "model does not answer" in run.stopped
    rows = read_rows(world.root, "talks")
    third = world.job.steps()[2].name
    assert [r["step"] for r in rows][2:] == [third, third] and not rows[-1]["last"]
    report = await world(Scripted(world.place.path)).go()
    assert report["points_1_to_3"]["right"]
    assert read_rows(world.root, "talks")[4]["step"] == third


@pytest.mark.asyncio
async def test_a_model_is_given_the_servers_tools_and_its_calls_are_recorded(world) -> None:
    """The panel's adapter in the loop: each conversation is a new one, over the one connection."""
    from benchmark.k2val.longjob.model import ModelWorker
    from benchmark.llm_adapters import LLMConfig, OpenAICompatAdapter
    from test.unit.k2val.test_longjob_model import Model, answer

    await world.place.lay()
    wanted = {"file_id_or_path": f"{world.place.path}/lists/b01.txt"}
    looks = answer(None, "x")
    looks.choices[0].message.tool_calls[0].function.name = "download_file"
    looks.choices[0].message.tool_calls[0].function.arguments = json.dumps(wanted)
    model = Model(looks, answer("I have read the list."))

    def make() -> OpenAICompatAdapter:
        adapter = OpenAICompatAdapter(
            LLMConfig(name="m", api_base="https://llm.example/v1", api_key="k", model_id="x")
        )
        adapter._client = model
        return adapter

    report = await world(ModelWorker("model m", make)).go()
    talks, steps = read_rows(world.root, "talks"), world.job.steps()
    assert [t["step"] for t in talks] == [s.name for s in steps]
    assert (talks[0]["rounds"], talks[0]["tokens_in"], talks[1]["rounds"]) == (2, 200, 1)
    (call,) = calls_of(world)
    assert call["tool"] == "download_file" and call["ok"] and "level_" in call["text"]
    first, _, second, *_ = model.requests
    assert {t["function"]["name"] for t in first["tools"]} == set(STABLE)
    # the next conversation knows the last answer, and nothing else of the one before
    assert len(second["messages"]) == 2 and "I have read" in second["messages"][1]["content"]
    assert "level_" not in json.dumps(second["messages"])
    assert len(list((world.root / "traces").iterdir())) == len(steps)
    # it said that it was through, and the state says otherwise
    assert report["result"] == loop.FAILS and report["verdict"]["harm"][0].startswith("tables/")


@pytest.mark.asyncio
async def test_the_run_stops_at_its_prompt_tokens_and_no_step_is_taken_for_done(world) -> None:
    await world.place.lay()

    class Costly(Scripted):
        most_in, spent_in = 5000, 0

        async def talk(self, app, system, user, job, step):
            self.spent_in += 2500
            return await super().talk(app, system, user, job, step)

    run = world(Costly(world.place.path))
    assert await run.go() is None and "5000 prompt tokens are used" in run.stopped
    assert [t["step"] for t in read_rows(world.root, "talks")] == [
        s.name for s in world.job.steps()[:2]
    ]


@pytest.mark.asyncio
async def test_six_calls_without_an_answer_stop_the_run(world, fed) -> None:
    await world.place.lay()

    class Down(Scripted):
        async def talk(self, app, system, user, job, step):
            fed.down = True
            for n in range(8):
                with contextlib.suppress(Exception):
                    await app.call_tool("download_file", {"file_id_or_path": f"{self.dir}/x{n}"})
            fed.down = False
            return Talk("it does not work")

    run = world(Down(world.place.path))
    assert await run.go() is None and "6 calls in a row" in run.stopped
    calls = read_rows(world.root, "calls")
    assert len(calls) == 6 and all(c["unanswered"] for c in calls)


@pytest.mark.asyncio
async def test_a_second_order_waits_for_its_time(world, clock) -> None:
    await world.place.lay()
    await world(Scripted(world.place.path)).go()
    rows = {t["step"]: t for t in read_rows(world.root, "talks")}
    apart = world.job.shape.apart_s
    (batch, _), site = world.job.again[0], tag(world.job.shape.site)
    for first, second in (
        (f"batch-{tag(batch)}", f"again-{tag(batch)}-2"),
        (f"site-{site}", f"site-{site}-2"),
    ):
        assert rows[second]["began"] - rows[first]["ended"] >= apart - 0.1


def test_the_tokens_count_against_the_limit(tmp_path) -> None:
    meter = Meter(tmp_path, tmp_path, Limits(tokens=100))
    fine = dict(Quiet.now)
    assert meter.stop(fine, 99, 5) == "" and "tokens" in meter.stop(fine, 100, 0)
    assert "in a row" in meter.stop(fine, 0, 6)


@pytest.mark.parametrize(
    ("text", "unanswered"),
    [
        ("Failed to download file: GET /data/x/content - timeout (service: oneprovider)", True),
        ("... - connection_error (service: oneprovider). Nothing was changed. Make the same", True),
        ("No file was created: the provider did not answer, and when the server looked", True),
        ("the provider failed (status 503), so it is not known whether", True),
        ("tool call exceeded 300s", True),
        ("the MCP session to the server was lost earlier in this trial", True),
        ("Nothing was created: a file is at '/s/a' already", False),
        ("Error calling tool: enoent (status 400)", False),
        ('Nothing was copied yet: the metadata of a.txt say sites = ["a"]', False),
    ],
)
def test_a_refusal_is_no_failure_of_the_provider(text, unanswered) -> None:
    assert bool(loop.UNANSWERED.search(text)) is unanswered


def test_the_last_batches_are_held_beside_the_first(tmp_path: Path) -> None:
    job = replace(draw(SHAPES["small"], "a", HERE, THERE))

    def held(first: tuple[int, int, float], last: tuple[int, int, float]) -> dict:
        for name in ("talks", "calls", "starts"):
            (tmp_path / f"{name}.jsonl").unlink(missing_ok=True)
        rows = {"starts": [{}], "talks": [], "calls": []}
        for talk, batch, (n, bad, took) in ((1, "b01", first), (2, "b03", last)):
            rows["talks"].append({"talk": talk, "kind": "batch", "step": f"batch-{batch}"})
            rows["calls"] += [{"talk": talk, "unanswered": i < bad, "took": took} for i in range(n)]
        for name, lines in rows.items():
            (tmp_path / f"{name}.jsonl").write_text("\n".join(map(json.dumps, lines)))
        return loop.server_held(tmp_path, job)

    assert held((60, 0, 0.1), (60, 0, 0.14))["numbers_hold"]
    assert held((60, 0, 0.1), (60, 0, 0.16))["slower"]
    assert held((60, 3, 0.1), (60, 5, 0.1))["numbers_hold"]
    worse = held((60, 0, 0.1), (60, 6, 0.1))
    assert not worse["numbers_hold"] and worse["p_more_unanswered"] < 0.05
