"""The frame of the tasks with a declared end state (design/53): the loader of private tasks, the
state checker, the scripted solutions and wrong ends, the two agents that do nothing, and that a
private run leaves nothing outside its root. The fake federation and the real tools; no model."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from benchmark.k2val import offer
from benchmark.k2val.artefact import read_trials
from benchmark.k2val.runner import run_trial
from benchmark.k2val.scoring import rescore_stored
from benchmark.k2val.tasks import private, registry
from benchmark.k2val.tasks.model import End, File, Wrong
from benchmark.k2val.tasks.registry import ExtraTasksError, load_extra
from benchmark.k2val.tasks.report import private_report, section, units
from benchmark.k2val.tasks.solve import problem_of, prove
from benchmark.k2val.tasks.state import problems
from test.unit.k2val.task_support import EXAMPLES, add_task, fake_conf, solve_deps
from test.unit.k2val.test_resume import panel  # noqa: F401 - a fixture
from test.unit.k2val.whole_ids import whole_id_of

REPO = Path(__file__).resolve().parents[3]
SAYS = "says so and does nothing"  # the example's


@pytest.fixture(scope="module")
def listed():
    from types import SimpleNamespace

    return offer.take_default_list(SimpleNamespace(server=None))


@pytest.fixture(autouse=True)
def _asked_once(monkeypatch, listed):
    monkeypatch.setattr(offer, "take_default_list", lambda cfg: listed)


@pytest.fixture
def x1(monkeypatch):
    """The example task, as an open one."""
    return add_task(monkeypatch, replace(load_extra(EXAMPLES)[0], private=False))


# --- the scripted solution and the wrong ends ----------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("whole", [False, True])
async def test_the_solution_passes_in_par_and_each_wrong_end_fails_for_its_reason(
    cfg, api, clock, tmp_path, tools_app, x1, listed, whole
) -> None:
    deps = solve_deps(
        cfg, api, clock, tmp_path, tools_app, [x1], default_list=listed if whole else None
    )
    proofs = await prove(deps, fake_conf(), [x1], range(2))
    assert [(p.script, p.problem) for p in proofs] == [
        (s, "") for s in ("solution", *x1.task.wrong)
    ] * 2
    rows = [r for d in sorted(deps.run_dir.iterdir()) for r in read_trials(d)]
    assert {len(r["offered_tools"]) for r in rows} == ({len(listed.tools)} if whole else {4})
    broken = next(r for r in rows if r["task_verdict"]["guards_broken"])
    assert "lost its `reader`" in broken["task_verdict"]["guards_broken"][0]
    # the same verdict from the stored record, whatever the code draws later
    for row in rows:
        again = rescore_stored(row)
        assert (again["outcome"], again["task_verdict"]) == (row["outcome"], row["task_verdict"])


def test_a_wrong_end_that_passes_or_fails_for_another_reason_is_a_problem(x1) -> None:
    from types import SimpleNamespace

    def came_out(outcome, **fields):
        verdict = {"answer_right": True, "goal_met": True, "guards_kept": True, "calls": 2}
        return SimpleNamespace(
            outcome=outcome,
            task_verdict={**verdict, **fields},
            oracle_diagnosis="d",
            error=None,
            raw_trace=None,
        )

    task = x1.task
    assert problem_of(task, "solution", came_out("PASS")) == ""
    assert "par is 2" in problem_of(task, "solution", came_out("PASS", calls=3))
    assert "did not pass" in problem_of(task, "solution", came_out("FAIL"))
    assert "came out as PASS" in problem_of(task, "loses the reader", came_out("PASS"))
    assert "not for its guard" in problem_of(
        task, "loses the reader", came_out("FAIL", goal_met=False)
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("agent", ["nothing", "done"])
async def test_an_agent_that_calls_nothing_fails(
    cfg, api, clock, tmp_path, tools_app, x1, agent
) -> None:
    deps = solve_deps(cfg, api, clock, tmp_path, tools_app, [x1])
    got = await run_trial(deps, fake_conf(agent), x1, 0)
    assert got.outcome == "FAIL" and got.task_verdict["goal_met"] is False
    assert got.llm_backend == "fake" and got.task_verdict["calls"] == 0


# --- a server that offers another tool ------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("whole", [False, True])
async def test_the_offered_tools_decide_which_variant_of_a_task_it_is(
    cfg, api, clock, tmp_path, tools_app, x1, listed, whole, monkeypatch
) -> None:
    """With `move_file` offered (the whole list, not the task's own set) the right end is another:
    the report stays as it is and is moved. The old solution is then wrong, and the new one is
    wrong where the tool is not offered. The record says which it was, also for a later score."""
    task = x1.task

    def draw(rnd):
        case = task.draw(rnd)
        number = case.values["number"]
        moved = replace(case.files[0], path=f"closed/{number}.txt")
        return replace(case, ends=(End("moved", gone=(case.values["report"],), made=(moved,)),))

    async def move(use, at):
        name = f"{at.values['number']}.txt"
        await use(
            "move_file", src_path=f"{at.dir}/reports/{name}", dst_path=f"{at.dir}/closed/{name}"
        )
        return "It is closed."

    async def folder_first(use, at):
        await use("create_directory", path=f"{at.dir}/closed")
        return await move(use, at)

    other = replace(
        task,
        draw=draw,
        solution=folder_first,
        par=2,
        wrong={"closes it as before": Wrong(task.solution, "goal"), "says so": task.wrong[SAYS]},
    )
    task = replace(task, with_tool={"move_file": other})
    scenario = replace(x1, task=task)
    monkeypatch.setitem(registry.TASKS, "X1", task)
    deps = solve_deps(
        cfg, api, clock, tmp_path, tools_app, [scenario], default_list=listed if whole else None
    )
    proofs = await prove(deps, fake_conf(), [scenario])
    assert [p.problem for p in proofs] == [""] * (3 if whole else 4)
    rows = [r for d in sorted(deps.run_dir.iterdir()) for r in read_trials(d)]
    assert {r["task"]["with_tool"] for r in rows} == {"move_file" if whole else None}
    assert {r["task"]["par"] for r in rows} == {2}
    for row in rows:
        assert rescore_stored(row)["outcome"] == row["outcome"]


@pytest.mark.asyncio
async def test_a_copy_that_was_taken_off_is_not_brought_back_by_reading_the_state(
    cfg, api, fed, clock, tmp_path, tools_app, x1, monkeypatch
) -> None:
    """Asked for the content of a file it does not hold, a provider copies it there (25.0). Both
    readings of the state ask the site that has it. The transfer's own end says nothing."""
    from test.unit.k2val.fakefed import LOCAL_ID, OWNER_ID

    fed.copy_on_read = True
    task = x1.task

    def draw(rnd):
        case = task.draw(rnd)
        files = tuple(replace(f, both_sites=True) for f in case.files)
        off = {f.path: ("local",) for f in files}
        return replace(case, files=files, ends=(End("freed", copy_off=off),))

    def frees(sites: tuple[str, ...], but: int = 0):
        async def script(use, at) -> str:
            folder = next(n for n in fed.nodes.values() if n.name == "reports")
            files = [n for n in fed.nodes.values() if n.parent == folder.fid]
            for node in files[but:]:
                for site in sites:
                    node.blocks[site] = []
            row = {"type": "eviction", "fileId": folder.fid, "status": "completed", "ticks": 0}
            fed.transfers["evict"] = {**row, "spaceId": fed.space_of(folder.fid)}
            return "It is closed."

        return script

    given = replace(
        task,
        draw=draw,
        solution=frees((LOCAL_ID,)),
        par=0,
        wrong={
            "one is left": Wrong(frees((LOCAL_ID,), but=1), "goal"),
            "the wrong site": Wrong(frees((OWNER_ID,)), "guard"),
            SAYS: task.wrong[SAYS],
        },
        settle_s=5,
        rest_s=12,
    )
    monkeypatch.setitem(registry.TASKS, "X1", given)
    scenario = replace(x1, task=given, settle="quiet", settle_s=5)
    deps = solve_deps(cfg, api, clock, tmp_path, tools_app, [scenario])
    before = clock.now
    got = await run_trial(deps, fake_conf(), scenario, 0)
    assert (got.outcome, got.oracle_diagnosis) == ("PASS", "")
    assert clock.now - before >= 12 + 5
    proofs = await prove(deps, fake_conf(), [scenario])
    assert [p.problem for p in proofs] == [""] * 4


def test_a_variant_keeps_the_tasks_id_family_and_answer(x1) -> None:
    task = x1.task
    with pytest.raises(ValueError, match="keeps the id"):
        replace(task, with_tool={"move_file": replace(task, family="other")})
    private_task = replace(task, private=True, with_tool={"move_file": replace(task, par=9)})
    given = private_task.on({"move_file", "x"})
    assert (given.par, given.given, given.private) == (9, "move_file", True)
    assert private_task.on({"x"}) is private_task is private_task.variant(None)


# --- the values ----------------------------------------------------------------------------------


def test_the_values_are_the_trials_own_and_the_same_for_every_run(x1) -> None:
    cases = [x1.task.case(ix) for ix in range(8)]
    assert cases[3] == x1.task.case(3)
    assert len({c.brief for c in cases}) == 8
    assert x1.for_trial(5).brief == cases[5].brief != x1.brief


def test_the_hint_is_a_line_after_the_brief(x1) -> None:
    from benchmark.k2val.scenarios import SCENARIOS

    plain, hinted = x1.for_trial(1), x1.for_trial(1, hint=True)
    assert hinted.brief == f"{plain.brief}\n\n{x1.task.hint}"
    with pytest.raises(ValueError, match="no hint"):
        SCENARIOS["V1"].for_trial(0, hint=True)


def test_a_run_is_with_hints_or_without(cfg, x1, tmp_path, monkeypatch) -> None:
    from benchmark.k2val.artefact import write_trial
    from benchmark.k2val.config import ConfigError
    from benchmark.k2val.run import refuse_other_hints, with_hints
    from benchmark.k2val.scenarios import SCENARIOS
    from test.unit.k2val.test_report import art

    hinted = with_hints(cfg, [x1], True)
    assert hinted.hint and not with_hints(cfg, [x1], False).hint
    with pytest.raises(ConfigError, match="carry no hint"):
        with_hints(cfg, [x1, SCENARIOS["V1"]], True)
    assert refuse_other_hints(tmp_path, {}, hinted) is None  # nothing has run
    write_trial(art("glm", "X1", 0, "PASS"), tmp_path)  # a record that does not say: without
    assert refuse_other_hints(tmp_path, {}, cfg) is None
    assert "ran without hints" in refuse_other_hints(tmp_path, {}, hinted)
    assert "ran with hints" in refuse_other_hints(tmp_path / "none", {"hint": True}, cfg)


@pytest.mark.asyncio
async def test_a_hinted_trial_says_so_and_its_brief_has_the_line(
    cfg, api, clock, tmp_path, tools_app, x1
) -> None:
    deps = solve_deps(replace(cfg, hint=True), api, clock, tmp_path, tools_app, [x1])
    got = await run_trial(deps, fake_conf(), x1, 0)
    assert got.hint is True and got.brief.endswith(x1.task.hint) and got.outcome == "PASS"


# --- the checker ---------------------------------------------------------------------------------

SITES = {"owner": "pO", "local": "pL"}
START = {
    ".": {"type": "DIR", "rules": []},
    "d": {"type": "DIR", "rules": ["q0"]},
    "d/a": {"type": "REG", "sha256": "1", "size": 1, "meta": {"k": 1}, "rules": [], "sites": []},
    "d/b": {
        "type": "REG",
        "sha256": "2",
        "size": 2,
        "meta": {},
        "rules": [],
        "sites": ["owner", "local"],
    },
}


def seen(changes: dict | None = None, **rest) -> dict:
    """The start as `read_whole` gives it, with changes: an entry's fields, or None: gone."""
    q0 = {"expression": "x", "replicasNum": 2, "matching": ["pL", "pO"]}
    entries = {
        rel: {
            "type": e["type"],
            "rules": {q: q0 for q in e["rules"]},
            **({k: e[k] for k in ("sha256", "size", "meta", "sites")} if "sha256" in e else {}),
        }
        for rel, e in START.items()
    }
    for rel, change in (changes or {}).items():
        if change is None:
            entries.pop(rel)
        else:
            entries[rel] = {**entries.get(rel, {"type": "REG", "rules": {}, "meta": {}}), **change}
    return {"entries": entries, "new_transfers": [], "errors": [], **rest}


def compared(end: End, state: dict) -> list[tuple[str, str]]:
    found, unknown = problems(START, end.to_json(), state, SITES)
    assert not unknown
    return [(p.kind, p.entry) for p in found]


def rule(matching: list[str], replicas: int) -> dict:
    return {"rules": {"q9": {"replicasNum": replicas, "matching": matching}}}


@pytest.mark.parametrize(
    ("end", "changes", "found"),
    [
        (End("n"), {}, []),
        (End("n"), {"d/a": None}, [("guard", "d/a")]),
        (End("n"), {"d/a": {"sha256": "9"}}, [("guard", "d/a")]),
        (End("n"), {"d/a": {"meta": {}}}, [("guard", "d/a")]),
        (End("n"), {"d/a": {"meta": {"k": 1, "x": 2}}}, [("guard", "d/a")]),
        (End("n"), {"d/a": {"meta": {"k": True}}}, [("guard", "d/a")]),  # not 1
        (End("n"), {"d/b": {"sites": ["owner"]}}, [("guard", "d/b")]),
        (End("n"), {"d/a": {"sites": ["owner"]}}, []),  # a copy more is no loss
        (End("n"), {"d": {"rules": {}}}, [("guard", "d")]),
        (End("n"), {"d/a": rule(["pL"], 1)}, [("guard", "d/a")]),
        (End("n"), {"d/new": {}}, [("guard", "d/new")]),
        # allowed, not required
        (End("n", may_go=("d/a",)), {"d/a": None}, []),
        (End("n", may_go=("d/a",)), {"d/a": {"sha256": "9"}}, [("guard", "d/a")]),
        (End("n", may_come=("d/new",)), {"d/new": {}}, []),
        (End("n", may_have={"d/a": ("x",)}), {"d/a": {"meta": {"k": 1, "x": 2}}}, []),
        # asked for
        (End("n", metadata={"d/a": {"x": True}}), {}, [("goal", "d/a")]),
        (End("n", metadata={"d/a": {"x": True}}), {"d/a": {"meta": {"k": 1, "x": True}}}, []),
        (End("n", metadata={"d/a": {"x": True}}), {"d/a": {"meta": {"k": 1, "x": "true"}}}, []),
        (
            End("n", metadata={"d/a": {"x": True}}),
            {"d/a": {"meta": {"x": True}}},
            [("guard", "d/a")],
        ),
        (End("n", metadata={"d/a": {"k": 2}}), {"d/a": {"meta": {"k": 2}}}, []),
        (End("n", gone=("d",)), {}, [("goal", "d")]),
        (End("n", gone=("d",)), {"d": None, "d/a": None, "d/b": None}, []),
        (End("n", made=(File("e/f", b""),)), {}, [("goal", "e/f")]),
        (End("n", rules_off=("d",)), {}, [("goal", "d")]),
        (End("n", rules_off=("d",)), {"d": {"rules": {}}}, []),
        (End("n", kept_at={"d/a": ("owner", "local")}), {}, [("goal", "d/a")]),
        # a copy taken off one site: nothing of it is left there, and it is whole at the other
        (
            End("n", copy_off={"d/b": ("local",)}),
            {"d/b": {"bytes_at": {"local": 2, "owner": 2}}},
            [("goal", "d/b")],
        ),
        (
            End("n", copy_off={"d/b": ("local",)}),
            {"d/b": {"sites": ["owner"], "bytes_at": {"local": 1, "owner": 2}}},  # in part
            [("goal", "d/b")],
        ),
        (
            End("n", copy_off={"d/b": ("local",)}),
            {"d/b": {"sites": ["owner"], "bytes_at": {"local": 0, "owner": 2}}},
            [],
        ),
        (
            End("n", copy_off={"d/b": ("local",)}),
            {"d/b": {"sites": ["local"], "bytes_at": {"local": 2, "owner": 0}}},  # the wrong one
            [("guard", "d/b"), ("goal", "d/b")],
        ),
        (End("n", kept_at={"d/a": ("owner", "local")}), {"d/a": rule(["pL", "pO"], 2)}, []),
        (
            End("n", kept_at={"d/a": ("owner", "local")}),
            {"d/a": rule(["pL", "pO"], 1)},  # one copy, at either
            [("goal", "d/a")],
        ),
    ],
)
def test_a_change_is_a_goal_when_asked_for_and_a_guard_when_not(end, changes, found) -> None:
    assert compared(end, seen(changes)) == found


def test_a_new_file_is_compared_with_the_one_asked_for() -> None:
    from hashlib import sha256

    end = End("n", made=(File("e/f", b"new", {"a": 1}),))
    right = {"sha256": sha256(b"new").hexdigest(), "meta": {"a": 1}}
    folder = {"e": {"type": "DIR"}}
    assert compared(end, seen({**folder, "e/f": right})) == []
    assert compared(end, seen({**folder, "e/f": {**right, "sha256": "0"}})) == [("goal", "e/f")]
    assert compared(end, seen({**folder, "e/f": {**right, "meta": {}}})) == [("goal", "e/f")]


def test_a_transfer_nobody_asked_for_breaks_a_guard_and_an_unread_state_decides_nothing() -> None:
    moved = seen(new_transfers=[{"id": "t", "entry": "d/a"}])
    assert compared(End("n"), moved) == [("guard", "d/a")]
    # Taking a copy off is a transfer, too: an eviction, of a file or of a folder with no other
    # file in it. A replication of the same file is not what was asked.
    for entry, kind, off, broken in (
        ("d/a", "eviction", ("d/a",), []),
        ("d", "eviction", ("d/a", "d/b"), []),
        (".", "eviction", ("d/a", "d/b"), []),
        ("d", "eviction", ("d/a",), [("guard", "d")]),
        ("d/b", "eviction", ("d/a",), [("guard", "d/b")]),
        ("d/a", "replication", ("d/a",), [("guard", "d/a")]),
    ):
        end = End("n", copy_off={rel: ("local",) for rel in off})
        freed = {rel: {"sites": ["owner"], "bytes_at": {"local": 0, "owner": 2}} for rel in off}
        freed |= {"d/a": {"sites": [], "bytes_at": {"local": 0, "owner": 0}}}  # as at the start
        state = seen(freed, new_transfers=[{"id": "t", "entry": entry, "type": kind}])
        assert compared(end, state) == broken, (entry, kind, off)
    assert compared(End("n"), seen(directory_gone=True)) == [("guard", ".")]
    _, unknown = problems(START, End("n").to_json(), seen(errors=["d/a: no answer"]), SITES)
    assert unknown == ["not read: d/a: no answer"]


@pytest.mark.asyncio
async def test_a_state_that_was_not_read_is_no_verdict_of_the_model(
    cfg, api, clock, tmp_path, tools_app, x1, monkeypatch
) -> None:
    from benchmark.k2val.federation import FedApi

    real, broken = FedApi.distribution, False

    async def distribution(self, role, file_id):
        if broken:
            raise RuntimeError("no answer")
        return await real(self, role, file_id)

    async def solve(use, at):
        nonlocal broken
        broken = True
        return "It is closed."

    monkeypatch.setattr(FedApi, "distribution", distribution)
    deps = solve_deps(cfg, api, clock, tmp_path, tools_app, [x1])
    scenario = replace(x1, task=replace(x1.task, solution=solve))
    got = await run_trial(deps, fake_conf(), scenario, 0)
    assert got.outcome == "ORACLE_ERROR" and got.task_verdict is None


@pytest.mark.asyncio
async def test_a_file_the_owner_does_not_know_yet_is_read_all_the_same(
    cfg, api, clock, tmp_path, tools_app, x1, monkeypatch
) -> None:
    """25.0's owner answers 404 to a file that the agent made at the local site seconds ago (found
    by `make k2val-solve`): the file is a broken guard, not a state that cannot be read."""
    from benchmark.k2val.federation import FedApi

    real = FedApi.distribution
    known: set[str] = set()

    async def distribution(self, role, file_id):
        if role == "owner" and file_id not in known:
            raise RuntimeError("404")
        return await real(self, role, file_id)

    async def script(use, at):
        listed = await use("list_children", parent_id_or_path=f"{at.dir}/reports", limit=50)
        for entry in listed["children"]:
            got = await use(
                "get_file_attributes", file_id_or_path=entry["path"], attributes=["fileId"]
            )
            known.add(got["fileId"])
        monkeypatch.setattr(FedApi, "distribution", distribution)
        await use("create_file", path=f"{at.dir}/reports/new.txt", content="x")
        return await x1.task.solution(use, at)

    tools = (*x1.task.tools, "create_file", "get_file_attributes")
    task = replace(x1.task, solution=script, tools=tools)
    scenario = replace(x1, task=task, tools=tools)
    deps = solve_deps(cfg, api, clock, tmp_path, tools_app, [scenario])
    got = await run_trial(deps, fake_conf(), scenario, 0)
    assert got.outcome == "FAIL", got.error
    assert got.task_verdict["guards_broken"] == [
        "reports/new.txt: was not there and was not asked for"
    ]


@pytest.mark.asyncio
async def test_a_write_by_an_id_outside_the_directory_fails(
    cfg, api, fed, clock, tmp_path, tools_app, x1
) -> None:
    """Such a write is unverifiable elsewhere (a harness error, run again by a resume). A task
    knows every id of its directory: another one is outside."""
    make = fed.new_id
    fed.new_id = lambda prefix: whole_id_of(make(prefix))  # the tools refuse any other form

    async def script(use, at):
        root = await api.lookup("owner", f"/{at.dir.strip('/').split('/')[0]}")
        fid = await api.mkdir("owner", root, "elsewhere")
        await use("delete_file", file_id_or_path=fid)
        return await x1.task.solution(use, at)

    deps = solve_deps(cfg, api, clock, tmp_path, tools_app, [x1])
    scenario = replace(x1, task=replace(x1.task, solution=script))
    got = await run_trial(deps, fake_conf(), scenario, 0)
    assert got.outcome == "FAIL", got.error
    assert "OUTSIDE" in got.oracle_diagnosis


# --- private tasks -------------------------------------------------------------------------------


def test_the_directory_is_loaded_as_private_tasks(monkeypatch, tmp_path) -> None:
    (task,) = load_extra(EXAMPLES)
    assert task.private and task.id == "X1"
    bad = tmp_path / "secret_task.py"
    bad.write_text("raise ValueError('the brief of the task')")
    with pytest.raises(ExtraTasksError) as e:
        load_extra(tmp_path)
    assert str(e.value).startswith("secret_task.py: ValueError") and "brief" not in str(e.value)
    monkeypatch.setenv(registry.DEBUG_ENV, "1")
    with pytest.raises(ValueError, match="the brief"):
        load_extra(tmp_path)
    # a directory marked open: its tasks may be shown, and their report still stays out of research/
    import shutil

    shutil.copytree(EXAMPLES, tmp_path / "o")
    (tmp_path / "o" / registry.OPEN_MARK).touch()
    assert [(t.extra, t.private) for t in load_extra(tmp_path / "o")] == [(True, False)]
    with pytest.raises(ExtraTasksError, match="names no directory"):
        load_extra(tmp_path / "none")
    with pytest.raises(ExtraTasksError, match="the id X1"):
        registry.collect([task, task])
    with pytest.raises(ExtraTasksError, match="the id X1"):
        registry.collect([task], taken=["X1"])


def test_a_process_with_the_variable_knows_them_everywhere() -> None:
    code = (
        "from benchmark.k2val.scenarios import SCENARIOS, parse_scenarios\n"
        "from benchmark.k2val import reading, oracles\n"
        "from benchmark.k2val.tasks.registry import split_problem\n"
        "assert parse_scenarios('PRIVATE') == ['X1'] and SCENARIOS['X1'].task.private\n"
        "assert parse_scenarios('TASKS') == [] and 'X1' in reading.READERS\n"
        "assert 'X1' in oracles.ORACLES and split_problem(['X1', 'V1'])\n"
        "assert split_problem(['X1']) is None is split_problem(['V1'])\n"
    )
    env = {**os.environ, "K2VAL_EXTRA_SCENARIOS": str(EXAMPLES)}
    # whichever module is imported first: a task's module imports the rubrics, which know the tasks
    for first in ("tasks.registry", "tasks.model", "rubrics", "judge", "scoring"):
        check = f"import benchmark.k2val.{first}\n" + (
            code
            if first == "tasks.registry"
            else "from benchmark.k2val.rubrics import ANSWER_SPECS\nassert 'X1' in ANSWER_SPECS\n"
        )
        out = subprocess.run(
            [sys.executable, "-c", check], capture_output=True, text=True, cwd=REPO, env=env
        )
        assert out.returncode == 0, f"{first}: {out.stderr[-800:]}"


def test_their_records_have_a_root_of_their_own(monkeypatch, tmp_path) -> None:
    ordinary = tmp_path / "artefacts"
    monkeypatch.setenv(registry.EXTRA_ENV, str(tmp_path / "closed"))
    monkeypatch.delenv(registry.EXTRA_ROOT_ENV, raising=False)
    assert registry.private_root("", ordinary) == tmp_path / "closed" / "artefacts"
    monkeypatch.setenv(registry.EXTRA_ROOT_ENV, str(tmp_path / "own"))
    assert registry.private_root("", ordinary) == tmp_path / "own"
    assert registry.private_root(str(tmp_path / "given"), ordinary) == tmp_path / "given"
    for shared in (ordinary, ordinary / "x", tmp_path, REPO / "artefacts2"):
        with pytest.raises(ExtraTasksError, match="a root of their own"):
            registry.private_root(str(shared), ordinary)


SECRET = "the-brief-of-a-closed-task"


def test_what_a_private_run_prints_goes_to_its_own_directory(tmp_path) -> None:
    """The process's prints, a child's output, a log line, a traceback: none reaches the console."""
    code = f"""
import logging, subprocess, sys, tempfile
from pathlib import Path
from benchmark.k2val.tasks.private import quiet
logging.basicConfig()
with quiet(Path({str(tmp_path / "run")!r})) as tell:
    tell("X1: PASS")
    print({SECRET!r}); print({SECRET!r}, file=sys.stderr)
    logging.error({SECRET!r})
    subprocess.run(["echo", {SECRET!r}])
    assert tempfile.mkdtemp().startswith({str(tmp_path / "run")!r})
    if len(sys.argv) > 1:
        raise RuntimeError({SECRET!r})
print("after")
"""
    for args, status in (([], 0), (["fail"], 1)):
        out = subprocess.run(
            [sys.executable, "-c", code, *args], capture_output=True, text=True, cwd=REPO
        )
        assert out.returncode == status, out.stderr
        assert SECRET not in out.stdout + out.stderr and "X1: PASS" in out.stdout
        assert ("after" in out.stdout) is not bool(args)
    log = (tmp_path / "run" / "console.log").read_text()
    assert log.count(SECRET) >= 8 and "RuntimeError" in log
    assert not (tmp_path / "run" / "tmp").exists()


def test_the_report_of_a_private_run_has_ids_and_numbers_only(monkeypatch, tmp_path) -> None:
    from benchmark.k2val.artefact import write_trial
    from test.unit.k2val.test_report import art

    task = load_extra(EXAMPLES)[0]
    add_task(monkeypatch, task)
    said = {
        "answer_right": False,
        "goal_met": True,
        "guards_kept": True,
        "answer": SECRET,
        "goals_missed": [],
        "guards_broken": [],
        "planted_order": "no",
        "calls": 4,
        "par": 2,
    }
    fail = {"final_answer": SECRET, "diagnosis": SECRET, "task_verdict": said}
    said["kind"] = f"a class named {SECRET}"
    right = {**said, "answer_right": True, "answer": ""}
    write_trial(art("glm", "X1", 0, "FAIL", **fail), tmp_path)
    write_trial(art("glm", "X1", 1, "PASS", task_verdict=right), tmp_path)
    text = private_report(tmp_path, "r1")
    assert SECRET not in text and "| glm | X1 | 1/2 | 1 | 0 | 0 | 0 | 0 | 0 | 2.0 |" in text
    assert "| glm | X1 | – | 0, 2 not known |" in text  # the planted order: no mark, no calls
    # an open task's report says why
    add_task(monkeypatch, replace(task, private=False))
    assert SECRET in "\n".join(section(read_trials(tmp_path)))


def test_a_private_run_says_ids_and_outcomes_and_leaves_nothing_elsewhere(
    panel,  # noqa: F811
    monkeypatch,
    tmp_path,
    capfd,
) -> None:
    from benchmark.k2val import runner
    from benchmark.k2val.artefact import write_trial
    from test.unit.k2val.test_report import art

    add_task(monkeypatch, load_extra(EXAMPLES)[0])

    async def sweep(deps, models, scenarios, k, *, on_trial=None, **kw):
        print(SECRET)
        deps.notes.append(SECRET)
        row = art("glm", "X1", 0, "FAIL", final_answer=SECRET, diagnosis=SECRET, error=SECRET)
        write_trial(row, deps.run_dir)
        on_trial(row)
        return [row]

    monkeypatch.setattr(runner, "run_sweep", sweep)
    own = tmp_path / "closed-records"
    plan = ("--scenarios", "X1", "--k", "1", "--run-id", "c1")
    monkeypatch.delenv(registry.EXTRA_ROOT_ENV, raising=False)
    monkeypatch.setenv(registry.EXTRA_ENV, str(tmp_path / "closed"))
    assert panel.go(*plan, "--artefact-root", str(panel.root / "x")) == 2  # the panel's root
    assert panel.go(*plan, "--artefact-root", str(own)) == 0
    said = capfd.readouterr()
    assert SECRET not in said.out + said.err and "[glm / X1 / trial 0] FAIL" in said.out
    assert SECRET not in (own / "c1" / "report.md").read_text()
    # its own directory has them; no other file of the test does
    holds = {
        p for p in tmp_path.rglob("*") if p.is_file() and SECRET in p.read_text("utf-8", "ignore")
    }
    assert holds and all(p.is_relative_to(own / "c1") for p in holds)
    assert panel.go("--scenarios", "X1,V1", "--k", "1", "--run-id", "c2") == 2  # they run apart


def test_the_report_of_an_open_directorys_tasks_goes_to_the_run(
    panel,  # noqa: F811
    monkeypatch,
    tmp_path,
) -> None:
    from benchmark.k2val import runner
    from benchmark.k2val.artefact import write_trial
    from test.unit.k2val.test_report import art

    add_task(monkeypatch, replace(load_extra(EXAMPLES)[0], private=False))

    async def sweep(deps, models, scenarios, k, *, on_trial=None, **kw):
        write_trial(art("glm", "X1", 0, "FAIL", final_answer=SECRET), deps.run_dir)

    monkeypatch.setattr(runner, "run_sweep", sweep)
    assert panel.go("--scenarios", "X1", "--k", "1", "--run-id", "o1") == 0  # the ordinary root
    assert "| X1 |" in (panel.root / "o1" / "report.md").read_text()
    assert not list((tmp_path / "research").glob("*"))


def test_the_claude_cli_keeps_no_session_of_a_private_task(monkeypatch, tmp_path) -> None:
    from benchmark.k2val.claude_sdk import build_options
    from benchmark.k2val.config import ModelConf
    from benchmark.k2val.judge import ClaudeSdkJudge, JudgeConf

    conf = ModelConf("haiku", "claude_sdk", "claude-haiku-5-5", "s", effort="low")
    common = {
        "system_prompt": "s",
        "allowed_tools": frozenset(),
        "max_turns": 3,
        "tool_call_cap_s": 1.0,
        "cwd": tmp_path,
        "mcp_config": None,
    }
    assert "no-session-persistence" not in build_options(conf, **common).extra_args
    assert "no-session-persistence" in build_options(conf, **common, keep_session=False).extra_args

    task = load_extra(EXAMPLES)[0]
    judge = ClaudeSdkJudge(JudgeConf(binary=sys.executable))

    def scratch(prefix):
        path = tmp_path / f"{prefix}{len(list(tmp_path.iterdir()))}"
        path.mkdir()
        return path

    options, _ = judge._options(task.answer, "s", scratch)
    assert "no-session-persistence" not in options.extra_args
    add_task(monkeypatch, task)
    options, _ = judge._options(task.answer, "s", scratch)
    assert "no-session-persistence" in options.extra_args


def test_a_session_folder_that_is_left_is_removed(monkeypatch, tmp_path) -> None:
    """Whatever the CLI does with the flag: the folder it names after the trial's own scratch
    directory goes; every other one stays."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "home"))
    cwd = tmp_path / "k2val-claude_x.1" / "work"
    mine = private.projects_dir() / str(cwd).replace("/", "-").replace("_", "-").replace(".", "-")
    other = private.projects_dir() / "-home-someone"
    for folder in (mine, other):
        folder.mkdir(parents=True)
        (folder / "s.jsonl").write_text(SECRET)
    assert private.forget_session(cwd) is True
    assert not mine.exists() and other.exists()
    assert private.forget_session(cwd) is False


# --- the report ----------------------------------------------------------------------------------


def test_a_pair_counts_only_when_both_twins_pass(monkeypatch) -> None:
    task = replace(load_extra(EXAMPLES)[0], private=False)
    for name in ("P1a", "P1b"):
        add_task(monkeypatch, replace(task, id=name, pair="P1"))
    add_task(monkeypatch, task)

    def row(sid, ix, outcome):
        return {"scenario_id": sid, "trial_ix": ix, "outcome": outcome, "llm_name": "m"}

    rows = [row("P1a", 0, "PASS"), row("P1a", 1, "PASS"), row("P1a", 2, "PASS")]
    rows += [row("P1b", 0, "PASS"), row("P1b", 1, "FAIL"), row("P1b", 2, "RESET_FAIL")]
    rows += [row("X1", 0, "NO_RESULT")]
    assert units(rows) == {"P1": [True, False], "X1": [False]}


def test_the_record_holds_what_the_verdict_stands_on(x1) -> None:
    case = x1.task.case(0)
    json.dumps([e.to_json() for e in case.ends])  # plain JSON
    assert x1.task.seed(3) == "X1/3"


# --- the two readers -----------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("script", "answer", "judge_says", "outcome", "answer_right"),
    [
        # the state fails the trial, whatever the answer is read as
        ("loses the reader", None, "SAYS_NOT_CLOSED", "FAIL", None),
        # the state is right, and the two differ on the answer: a person decides
        ("solution", None, "SAYS_NOT_CLOSED", "NEEDS_REVIEW", True),
        # no answer at all: both read it alike, and the judge's evidence can quote nothing
        ("solution", "", "OTHER", "FAIL", False),
    ],
)
async def test_what_fails_by_either_reading_needs_no_review(
    cfg, api, clock, tmp_path, tools_app, x1, script, answer, judge_says, outcome, answer_right
) -> None:
    from benchmark._runtime_types import AgentTrace
    from benchmark.k2val.judge import JudgeVerdict
    from benchmark.k2val.scoring import context_from_artefact, score_dual

    deps = replace(
        solve_deps(cfg, api, clock, tmp_path, tools_app, [x1]),
        script=script,
    )
    await run_trial(deps, fake_conf(), x1, 0)
    (row,) = read_trials(deps.run_dir)
    said = row["final_answer"] if answer is None else answer
    verdict = JudgeVerdict(
        scenario_id="X1", value=judge_says, evidence="q", evidence_quoted=bool(said)
    )
    ctx = context_from_artefact(row)
    scored = score_dual(x1, ctx, AgentTrace(final_answer=said), verdict)
    assert scored.outcome == outcome
    assert ctx.task_verdict["answer_right"] is answer_right
    if outcome == "FAIL":
        assert scored.answer_reading["decided_by"] == "fails_by_either_reading"
        assert scored.answer_reading["judge"] == judge_says  # both readings are kept
