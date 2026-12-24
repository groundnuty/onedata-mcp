"""Phase B's round plans (`benchmark/k2val/phaseb_rounds/round-<N>.toml`, `phaseb_plan`, design/23):
the plan files themselves, the invariants the queue relies on, and the parser's refusals. Offline;
no model, federation or queue is started."""

from __future__ import annotations

import re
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
    assert plan_mod.available_rounds() == [1, 2, 3]  # the numbered plans
    assert plan_mod.available_plans() == [1, 2, 3, "c"]  # and phase C's named one
    for n in plan_mod.available_plans():
        plan = plan_mod.load(n)
        assert plan.number == n and plan_mod.problems(plan) == [], plan.source
    assert cli("check").returncode == 0 and cli("check", "1", "2", "3", "c").returncode == 0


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
    trees = plan_mod.server_trees()
    assert (trees[1], trees[2]) == (plan_mod.load(1).server_tree, p.server_tree)
    assert p.arm_title.startswith("b2 ")
    configs = [r.configs[0] for lane in p.lanes[:3] for r in lane.runs]
    assert len(configs) == len(set(configs)) == 14 and "qwen36" not in configs
    # batch 6's runs are written down: the placeholder is gone
    assert not p.lane("val").pending
    assert [r.rid for r in p.lane("val").runs] == ["b2-smoke-1", "b6-smoke-1", "b6-bielik-1"]


def test_round_3s_plan_is_the_newest_models_and_bielik_on_the_simplified_server() -> None:
    p = plan_mod.load(3)
    # onedata_mcp/'s tree of the simplified server (design/31), phase C's too
    assert p.server_tree == "64b1f6759eb9d97042869338b2d2c8bf5ac24b69" and p.prefix == "ppam-b3-"
    assert plan_mod.server_trees()[3] == p.server_tree
    assert p.arm_title.startswith("b3 ") and p.start_together == ("1", "2")
    assert [(lane.id, lane.stage, lane.title) for lane in p.lanes] == [
        ("1", 1, "LLM Lab"),
        ("2", 1, "the subscription"),
    ]
    assert [r.rid for r in p.lane("1").runs] == ["ppam-b3-qwen38", "ppam-b3-bielik"]
    assert [r.rid for r in p.lane("2").runs] == ["ppam-b3-sonnet56"]
    runs = [r for _, r in p.runs({})]
    assert all(r.is_ppam and (r.k, r.trials()) == (8, 144) for r in runs)
    assert sum(r.trials() for r in runs) == 432
    assert not any(lane.pending for lane in p.lanes) and plan_mod.problems(p) == []


def test_a_conditional_run_is_in_the_plan_by_its_environment() -> None:
    p = plan_mod.load(1)
    ids = lambda env: [r.rid for _, r in p.runs(env)]  # noqa: E731
    assert "transfers-k8-bielik" in ids({})  # unset: the default, 1
    assert "transfers-k8-bielik" in ids({"PHASEB_TRANSFERS_BIELIK": ""})  # empty is unset
    assert "transfers-k8-bielik" in ids({"PHASEB_TRANSFERS_BIELIK": "1"})
    assert "transfers-k8-bielik" not in ids({"PHASEB_TRANSFERS_BIELIK": "0"})
    assert "transfers-k8-bielik" not in ids({"PHASEB_TRANSFERS_BIELIK": "yes"})  # == 1 or not in


def test_the_command_line_prints_what_the_queue_reads() -> None:
    assert cli("rounds").stdout.split() == ["1", "2", "3"]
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
    [
        ["tree", "7"],
        ["lanes", "x"],
        ["records", "2", "nope"],
        ["pending", "2"],
        ["bogus"],
        [],
        ["tree", "../c"],  # no path out of the plans' directory
        ["tree", "C"],
        ["phase"],
    ],
)
def test_the_command_line_refuses_what_it_cannot_read(args: list[str]) -> None:
    assert cli(*args).returncode == 2


# --- phase C's named plan ------------------------------------------------------------------------


def test_phase_cs_plan_is_a_named_plan_of_one_ppam_run_per_model_in_the_frameworks_order() -> None:
    p = plan_mod.load("c")
    assert (p.number, p.phase, p.prefix) == ("c", "C", "ppam-c-")
    assert p.arm_title.startswith("c (phase C")
    assert [lane.id for lane in p.lanes] == ["glm47", "granite41", "lfm3", "gemma"]
    assert [lane.stage for lane in p.lanes] == [1, 1, 1, 1]
    for lane in p.lanes:  # PPAM's 18 at K=8 on one config, run id ppam-c-<config>
        (run,) = lane.runs
        assert run.rid == f"ppam-c-{lane.id}" and run.configs == (lane.id,) and run.is_ppam
        assert (run.k, run.trials()) == (8, 144)
    assert sum(r.trials() for _, r in p.runs({})) == 576
    # the framework serves one HPC model at a time: only gemma (LLM Lab) starts with no --lane
    assert p.start_together == ("gemma",)
    assert {r.configs[0]: r.seconds for _, r in p.runs({})} == {
        "glm47": 4500, "granite41": 5700, "lfm3": 5500, "gemma": 4860,
    }  # fmt: skip
    assert plan_mod.problems(p) == []


def test_phase_cs_plan_reminds_of_each_hpc_models_second_run_on_ppams_server() -> None:
    """Each HPC model runs twice, on the present server (its lane) and on PPAM's `08e201b`, which
    the queue cannot do (it takes no server checkout): the lane says so. Gemma has run on both."""
    p = plan_mod.load("c")
    for lane_id in ("glm47", "granite41", "lfm3"):
        (text,) = p.lane(lane_id).pending
        assert f"ppam-c-snapshot-{lane_id}" in text and "08e201b" in text
    assert p.lane("gemma").pending == ()
    assert "devstral2" not in [c for _, r in p.runs({}) for c in r.configs]


def test_phase_cs_server_tree_is_a_placeholder_until_the_mature_server_is_merged() -> None:
    """Batch 10's merge defines the mature server by its `onedata_mcp/` tree (batch 9's, which
    the plan named first, is superseded by M-118's rewording; design/30); while the plan names
    none the queue refuses a real start and the report leaves the mature arm empty. Naming it is
    one edit (design/23, "Phase C"), and the plan then holds a tree object, never anything else.
    The numbered rounds' trees stay what the phase B report reads: a named plan is not one of
    them, whether it names a tree or not."""
    tree = plan_mod.load("c").server_tree
    assert tree == "" or re.fullmatch(r"[0-9a-f]{40}", tree)
    assert tree != "f27bfe99e7fcc0bd1f0d96b161811e6c0c1e5e14"  # batch 9's merge, `24ac0ef`
    assert plan_mod.server_trees() == {n: plan_mod.load(n).server_tree for n in (1, 2, 3)}
    assert plan_mod.available_rounds() == [1, 2, 3]


def test_phase_cs_server_is_the_present_one_and_gemma_keeps_the_tree_it_was_measured_on() -> None:
    p = plan_mod.load("c")
    assert p.server_tree == "2a719e93090fe1b36bde53e087bfedfe7835759e"
    assert p.measured_trees == {"gemma": "788cb3d3c67950707f00453591f655d5d4190872"}


def test_a_plan_names_no_measured_tree_unless_it_says_so() -> None:
    assert plan_mod.parse(raw()).measured_trees == {}
    p = plan_mod.parse(raw(measured_trees={"x": "cd" * 20}))
    assert p.measured_trees == {"x": "cd" * 20} and plan_mod.problems(p) == []


@pytest.mark.parametrize("bad", ["cd" * 20, ["x"], {"x": "cdcdcdcd"}, {"x": 3}, {"x": ""}])
def test_a_measured_tree_is_a_full_tree_object_by_config(bad: object) -> None:
    with pytest.raises(PlanError, match="measured_trees"):
        plan_mod.parse(raw(measured_trees=bad))


def test_a_measured_tree_of_a_config_with_no_ppam_run_is_a_problem() -> None:
    """A mistyped config would leave its records out of the report without a word of why."""
    p = plan_mod.parse(raw(measured_trees={"gema": "cd" * 20}))
    assert plan_mod.problems(p) == ["measured_trees names no config of a PPAM run: gema"]


def test_a_named_plan_takes_its_prefix_and_phase_from_its_name_and_its_file() -> None:
    p = plan_mod.parse(raw(round="d-two", phase="D"))
    assert (p.number, p.prefix, p.phase) == ("d-two", "ppam-d-two-", "D")
    assert p.lane("1").runs[0].rid == "ppam-d-two-x" and plan_mod.problems(p) == []
    assert p.arm_title == "d-two"
    assert plan_mod.parse(raw()).phase == "B"  # a round's phase is B unless its file says
    assert plan_mod.parse(raw(arm_title="mine")).arm_title == "mine"


@pytest.mark.parametrize(
    ("name", "why"),
    [
        ("C", "round must be a positive integer, or a name"),
        ("2x", "round must be a positive integer, or a name"),
        ("c_d", "round must be a positive integer, or a name"),
        ("c d", "round must be a positive integer, or a name"),
        ("-c", "round must be a positive integer, or a name"),
        ("", "round must be a positive integer, or a name"),
        ("b2", "another arm's name"),  # `ppam-b2-` is round 2's prefix
        ("b10", "another arm's name"),
        ("snapshot", "another arm's name"),  # phase A's
        ("master", "another arm's name"),
    ],
)
def test_a_plans_name_may_be_no_other_arms_prefix(name: str, why: str) -> None:
    with pytest.raises(PlanError, match=why):
        plan_mod.parse(raw(round=name))


@pytest.mark.parametrize("phase", ["", "toolong", 3, "a b"])
def test_a_plans_phase_is_a_short_word(phase: object) -> None:
    with pytest.raises(PlanError, match="phase must be a short word"):
        plan_mod.parse(raw(phase=phase))


def test_a_key_is_a_number_or_a_name_and_a_path_is_never_a_key(tmp_path: Path) -> None:
    assert plan_mod.plan_key("2") == 2 and plan_mod.plan_key("02") == 2
    assert plan_mod.plan_key("c") == "c" and plan_mod.plan_key("c-1") == "c-1"
    for bad in ("../c", "c/x", "C", "c;ls", ""):
        with pytest.raises(PlanError, match="neither a round's number nor a plan's name"):
            plan_mod.load(bad, tmp_path)
    (tmp_path / "round-c.toml").write_text('round = "c"\nlane = []\n')
    (tmp_path / "round-C.toml").write_text('round = "c"\nlane = []\n')  # no name: never listed
    (tmp_path / "round-4.toml").write_text("round = 4\nlane = []\n")
    assert plan_mod.available_plans(tmp_path) == [4, "c"]
    assert plan_mod.load("c", tmp_path).prefix == "ppam-c-"
    with pytest.raises(PlanError, match=r"no plan for round d.*rounds with a plan: 4, c"):
        plan_mod.load("d", tmp_path)
    (tmp_path / "round-e.toml").write_text('round = "f"\nlane = []\n')
    with pytest.raises(PlanError, match="says round f"):
        plan_mod.load("e", tmp_path)


def test_the_command_line_reads_a_named_plan_as_it_reads_a_round() -> None:
    assert cli("plans").stdout.split() == ["1", "2", "3", "c"]
    assert cli("rounds").stdout.split() == [
        "1",
        "2",
        "3",
    ]  # the numbered ones: the phase B report's
    assert cli("phase", "c").stdout.strip() == "C" and cli("phase", "2").stdout.strip() == "B"
    assert cli("tree", "c").stdout.strip() == plan_mod.load("c").server_tree
    assert cli("together", "c").stdout.split() == ["gemma"]
    assert [x.split("|")[0] for x in cli("lanes", "c").stdout.splitlines()] == [
        "glm47", "granite41", "lfm3", "gemma",
    ]  # fmt: skip
    assert cli("records", "c", "glm47").stdout.splitlines() == ["ppam-c-glm47|glm47|PPAM|8|4500"]
    assert cli("records", "c", "lfm3").stdout.splitlines() == ["ppam-c-lfm3|lfm3|PPAM|8|5500"]
    assert cli("pending", "c", "gemma").stdout == ""
    assert cli("check", "c").returncode == 0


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
