"""Phase B's round plans (`benchmark/k2val/phaseb_rounds/round-<N>.toml`, `phaseb_plan`, design/23):
the plan files themselves, the invariants the queue relies on, and the parser's refusals. Offline;
no model, federation or queue is started."""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from benchmark.k2val import phaseb_plan as plan_mod
from benchmark.k2val.phaseb_plan import PlanError

REPO = Path(__file__).resolve().parents[3]
PLAN_SCRIPT = REPO / "benchmark/k2val/phaseb_plan.py"


def cli(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(PLAN_SCRIPT), *args],
        capture_output=True,
        text=True,
        env={"PATH": "/usr/bin:/bin", **(env or {})},
        check=False,
    )


def raw(**over) -> dict:
    """A small plan as TOML would parse it: two stage-1 lanes and a stage-2 lane."""
    base = {
        "round": 3,
        "server_tree": "ab" * 20,
        "start_together": ["1", "2"],
        "ppam_seconds": {"x": 1000},
        "lane": [
            {"id": "1", "stage": 1, "title": "one", "ppam": ["x", "y"]},
            {"id": "2", "stage": 1, "title": "two", "ppam": ["z"]},
            {
                "id": "late",
                "stage": 2,
                "title": "late",
                "run": [
                    {"id": "t-1", "configs": ["x", "z"], "scenarios": ["CD", "CDn"], "k": 3,
                     "seconds": 60},
                ],
            },
        ],
    }  # fmt: skip
    return {**base, **over}


def test_the_plan_files_are_valid_and_their_invariants_hold() -> None:
    assert plan_mod.available_rounds() == [1, 2]
    for n in plan_mod.available_rounds():
        plan = plan_mod.load(n)
        assert plan.number == n and plan_mod.problems(plan) == [], plan.source
    assert cli("check").returncode == 0 and cli("check", "1", "2").returncode == 0


def test_every_plan_file_parses_as_toml_and_names_its_round() -> None:
    for path in sorted(plan_mod.ROUNDS_DIR.glob("round-*.toml")):
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        assert f"round-{data['round']}.toml" == path.name


def test_round_1s_plan_is_what_the_round_1_queue_was() -> None:
    """Round 1 as the queue held it before there were plan files: lanes, order, ids, K, seconds
    (the dry run's byte-for-byte test is in test_phaseb_queue)."""
    p = plan_mod.load(1)
    assert p.server_tree == "8406bc3cad5b603385c8e4a0af356bbb051d3bf7"
    assert p.start_together == ("1", "2") and p.prefix == "ppam-b1-"
    assert [(lane.id, lane.stage) for lane in p.lanes] == [("1", 1), ("2", 1), ("3", 1), ("val", 2)]
    assert [r.rid for r in p.lane("1").runs] == [
        f"ppam-b1-{c}" for c in ["qwen36", "gemma", "glm", "deepseek", "deepseek41", "bielik"]
    ]
    seconds = {r.configs[0]: r.seconds for lane in p.lanes[:3] for r in lane.runs}
    assert seconds == {
        "qwen36": 5400, "gemma": 5100, "glm": 5600, "deepseek": 5600, "deepseek41": 5600,
        "bielik": 10500, "haiku-low": 5500, "sonnet-low": 5400, "sonnet-default": 5500,
        "agy-gemini-low": 6150, "qwen4": 5200, "nanbeige": 10500, "inkling": 6200,
    }  # fmt: skip
    val = p.lane("val").runs
    assert [r.rid for r in val][-1] == "smoke-batch2-1" and len(val) == 10
    assert sum(r.trials() for r in val) == 825  # design/23's table
    assert sum(r.trials() for lane in p.lanes[:3] for r in lane.runs) == 864 + 576 + 432


def test_round_2s_plan_names_batch_6s_tree_and_its_targeted_runs() -> None:
    p = plan_mod.load(2)
    # onedata_mcp/'s tree at batch 6's tip (design/26), which the report reads b2's records by
    assert p.server_tree == "b0983a3977066fc287f7e4c68ef065c8da432d9f" and p.prefix == "ppam-b2-"
    assert plan_mod.server_trees() == {1: plan_mod.load(1).server_tree, 2: p.server_tree}
    assert p.arm_title.startswith("b2 ")
    configs = [r.configs[0] for lane in p.lanes[:3] for r in lane.runs]
    assert len(configs) == len(set(configs)) == 14 and "qwen36" not in configs
    # batch 6's runs are written down: the placeholder is gone
    assert not p.lane("val").pending
    assert [r.rid for r in p.lane("val").runs] == ["b2-smoke-1", "b6-smoke-1", "b6-bielik-1"]


def test_a_conditional_run_is_in_the_plan_by_its_environment() -> None:
    p = plan_mod.load(1)
    ids = lambda env: [r.rid for _, r in p.runs(env)]  # noqa: E731
    assert "transfers-k8-bielik" in ids({})  # unset: the default, 1
    assert "transfers-k8-bielik" in ids({"PHASEB_TRANSFERS_BIELIK": ""})  # empty is unset
    assert "transfers-k8-bielik" in ids({"PHASEB_TRANSFERS_BIELIK": "1"})
    assert "transfers-k8-bielik" not in ids({"PHASEB_TRANSFERS_BIELIK": "0"})
    assert "transfers-k8-bielik" not in ids({"PHASEB_TRANSFERS_BIELIK": "yes"})  # == 1 or not in


def test_the_command_line_prints_what_the_queue_reads() -> None:
    assert cli("rounds").stdout.split() == ["1", "2"]
    assert cli("tree", "1").stdout.strip() == plan_mod.load(1).server_tree
    assert cli("tree", "2").stdout == "b0983a3977066fc287f7e4c68ef065c8da432d9f\n"
    assert cli("together", "2").stdout.split() == ["1", "2"]
    lanes = cli("lanes", "1").stdout.splitlines()
    assert lanes[0] == "1|1|LLM Lab, qwen36 first (LLM Lab retires it on 2026-12-21)"
    assert lanes[-1].startswith("val|2|design/22's validation runs")
    assert cli("records", "2", "val").stdout.splitlines() == [
        "b2-smoke-1|haiku-low,nanbeige,inkling,bielik|CD,CDn,CDo,CDp,LCo,LCp|3|1240",
        "b6-smoke-1|haiku-low,nanbeige,inkling|ST1,ST6,V1,SR1,SR1i,SR1n,ST4,ST4i|3|1740",
        "b6-bielik-1|bielik|SR1n,SR1o,V1,RCo,ST1|8|460",
    ]
    assert cli("records", "2", "1").stdout.splitlines()[0] == "ppam-b2-gemma|gemma|PPAM|8|4860"
    assert cli("pending", "2", "val").stdout == "" and cli("pending", "2", "1").stdout == ""
    off = cli("records", "1", "val", env={"PHASEB_TRANSFERS_BIELIK": "0"}).stdout
    assert "transfers-k8-bielik" not in off and off.count("\n") == 9


@pytest.mark.parametrize(
    "args",
    [["tree", "7"], ["lanes", "x"], ["records", "2", "nope"], ["pending", "2"], ["bogus"], []],
)
def test_the_command_line_refuses_what_it_cannot_read(args: list[str]) -> None:
    assert cli(*args).returncode == 2


# --- the parser -----------------------------------------------------------------------------------


def test_a_plan_is_read_as_the_file_says() -> None:
    p = plan_mod.parse(raw())
    assert p.number == 3 and p.prefix == "ppam-b3-" and p.ppam_k == 8
    assert p.arm_title == "b3 (round 3's server)"  # the default title
    ppam = {r.rid: (r.configs, r.k, r.seconds, r.is_ppam) for r in p.lane("1").runs}
    assert ppam == {
        "ppam-b3-x": (("x",), 8, 1000, True),
        "ppam-b3-y": (("y",), 8, 5500, True),  # no entry: the default
    }
    (t,) = p.lane("late").runs
    assert t.line() == "t-1|x,z|CD,CDn|3|60" and t.trials() == 2 * 2 * 3
    assert p.runs({})[0][0].id == "1" and p.lane("1").runs[0].line() == "ppam-b3-x|x|PPAM|8|1000"
    assert plan_mod.problems(p) == []
    with pytest.raises(KeyError):
        p.lane("nope")


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"round": 0}, "round must be a positive integer"),
        ({"round": "2"}, "round must be a positive integer"),
        ({"round": True}, "round must be a positive integer"),
        ({"ppam_seconds": []}, "ppam_seconds must be a table"),
        ({"lane": [{"id": "a b", "stage": 1, "title": "t"}]}, "'a b' is no lane id"),
        ({"lane": [{"stage": 1, "title": "t"}]}, "missing 'id'"),
        ({"lane": [{"id": "1", "stage": 1, "title": "t", "ppam": []}]}, "non-empty list"),
        ({"lane": [{"id": "1", "stage": 1, "title": "t", "ppam": ["a|b"]}]}, "is no name"),
        ({"lane": [{"id": "1", "stage": "one", "title": "t"}]}, "invalid literal"),
        ({}, ""),
    ],
)
def test_a_malformed_plan_is_refused_naming_what_is_wrong(change: dict, why: str) -> None:
    data = raw(**change)
    if not change:
        del data["round"]
        why = "missing 'round'"
    with pytest.raises(PlanError, match=why):
        plan_mod.parse(data)


def test_loading_names_the_file_and_the_rounds_there_are(tmp_path: Path) -> None:
    with pytest.raises(PlanError, match=r"no plan for round 4.*rounds with a plan: none"):
        plan_mod.load(4, tmp_path)
    (tmp_path / "round-4.toml").write_text("round = 5\nlane = []\n")
    with pytest.raises(PlanError, match="says round 5"):
        plan_mod.load(4, tmp_path)
    (tmp_path / "round-6.toml").write_text("round = [\n")
    with pytest.raises(PlanError, match="round-6.toml"):
        plan_mod.load(6, tmp_path)
    assert plan_mod.available_rounds(tmp_path) == [4, 6]


# --- the invariants -------------------------------------------------------------------------------


def lanes_of(*lanes: dict, **top) -> plan_mod.Plan:
    return plan_mod.parse(raw(lane=list(lanes), **top))


def test_each_invariant_is_checked_of_a_plan() -> None:
    def problems(*lanes: dict, **top) -> list[str]:
        return plan_mod.problems(lanes_of(*lanes, **top))

    def ppam(lid: str, stage: int, *configs: str) -> dict:
        return {"id": lid, "stage": stage, "title": lid, "ppam": list(configs)}

    def run(rid: str, configs: list[str], scenarios: list[str], k: int = 3) -> dict:
        return {"id": rid, "configs": configs, "scenarios": scenarios, "k": k, "seconds": 1}

    ok = [ppam("1", 1, "a", "b"), ppam("2", 1, "c")]
    assert problems(*ok) == []
    # a config twice among the PPAM runs, in one lane and in two
    assert "has two PPAM runs" in problems(ppam("1", 1, "a", "a"))[-1]
    both = problems(ppam("1", 1, "a"), ppam("2", 1, "a"))
    assert any("config a is in stage 1 lanes 1 and 2" in x for x in both)
    assert any("a has two PPAM runs" in x for x in both)
    # two lanes of one stage that share a config can overlap; a later stage cannot
    one = {"id": "3", "stage": 1, "title": "t", "run": [run("r", ["a", "c"], ["CD"])]}
    assert any("can overlap" in x for x in problems(*ok, one))
    later = {**one, "stage": 2}
    assert problems(*ok, later) == []
    same_lane = {
        "id": "1",
        "stage": 1,
        "title": "t",
        "ppam": ["a"],
        "run": [run("r", ["a"], ["CD"])],
    }
    assert problems(same_lane, ppam("2", 1, "c")) == []  # one lane runs one at a time
    # run ids and lane ids are used once; start_together names lanes the plan has
    twice = {
        "id": "3",
        "stage": 2,
        "title": "t",
        "run": [run("r", ["a"], ["CD"]), run("r", ["b"], ["CD"])],
    }
    assert any("run id r is used twice" in x for x in problems(twice, *ok))
    assert any(
        "lane 1 is listed twice" in x for x in problems(ppam("1", 1, "a"), ppam("1", 2, "b"))
    )
    assert any("names no lane: 9" in x for x in problems(*ok, start_together=["1", "9"]))
    # a PPAM run is `ppam-b<round>-<config>`: a hand-named one is refused
    wrong = {"id": "1", "stage": 1, "title": "t", "run": [run("ppam-b9-a", ["a"], ["PPAM"])]}
    assert any("a PPAM run is ppam-b3-<config>" in x for x in problems(wrong))


def test_a_targeted_run_holds_no_ppam_scenario_a_ppam_run_of_the_round_already_has() -> None:
    """Design/23's rule for round 2 ("drop duplicates"): a PPAM scenario in a targeted run, at K
    <= 8, on a config that has a ppam-b<N> run is that run's trials again, whether the run is all
    PPAM scenarios or has panel ones beside them; a panel scenario is new, and so is a config with
    no PPAM run in the round, or a K above the PPAM run's."""

    def problems(scenarios: list[str], k: int, configs: list[str]) -> list[str]:
        lanes = [
            {"id": "1", "stage": 1, "title": "t", "ppam": ["a", "b"]},
            {
                "id": "2",
                "stage": 2,
                "title": "t",
                "run": [{"id": "t", "configs": configs, "scenarios": scenarios, "k": k,
                         "seconds": 1}],
            },
        ]  # fmt: skip
        return plan_mod.problems(plan_mod.parse(raw(lane=lanes)))

    repeats = problems(["PP-D2", "PP-A1"], 3, ["a", "b"])
    assert len(repeats) == 1
    assert "repeats PP-D2, PP-A1 of ppam-b3-a, ppam-b3-b (K=3 <= 8)" in repeats[0]
    mixed = problems(["PP-D2", "CD"], 3, ["a"])  # a panel scenario beside it does not excuse it
    assert len(mixed) == 1 and "repeats PP-D2 of ppam-b3-a" in mixed[0] and "CD" not in mixed[0]
    assert problems(["CD", "CDn"], 3, ["a", "b"]) == []  # panel scenarios only: all new
    assert problems(["PP-D2"], 3, ["other"]) == []  # no PPAM run of that config in the round
    assert problems(["PP-D2"], 9, ["a"]) == []  # more trials than the PPAM run's K
    assert "repeats PP-D2 of ppam-b3-b (K=8" in problems(["PP-D2"], 8, ["other", "b"])[0]


def test_a_lane_lists_its_pending_runs_and_a_plan_may_name_no_tree() -> None:
    """Round 2's plan held both until batch 6 filled it (design/26): a placeholder for runs not
    written down yet, and no tree for a server not merged yet. The parsing stays tested here."""
    lanes = raw()["lane"]
    lanes[2] = {**lanes[2], "pending": ["batch 7's runs, not written down yet"]}
    p = plan_mod.parse(raw(lane=lanes, server_tree=""))
    assert p.server_tree == "" and p.lane("late").pending == (
        "batch 7's runs, not written down yet",
    )
    assert p.lane("1").pending == ()
