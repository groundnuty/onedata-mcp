"""Phase C's report (`benchmark.k2val.phasec`, design/23): PPAM's own run beside the re-run's two
arms, per config, over fake records and a fake replay. No network, no model, no federation."""

from __future__ import annotations

import dataclasses
import json
import subprocess
from pathlib import Path

import pytest

from benchmark._per_llm_spaces import PER_LLM_SPACE
from benchmark.k2val import phaseb_plan, phasec, ppam_report
from benchmark.k2val.phaseb import MASTER_COMMIT, SNAPSHOT_COMMIT
from test.unit.k2val.test_phaseb_report import TREE, cells, passes, put, rec

REPO = Path(__file__).resolve().parents[3]
MATURE = "9" * 40  # the harness commit a phase C re-run would be pinned to
OTHER_TREE = "7" * 40


@pytest.fixture(autouse=True)
def corrected_from_the_record(monkeypatch) -> None:
    """The corrected layer reads a stored trial's oracle context again; a fake record has none."""
    monkeypatch.setattr(ppam_report, "corrected_pass", lambda row, **kw: row.get("_corrected"))


def replay_row(
    llm: str,
    scenario: str,
    ix: int,
    *,
    measured: bool,
    parser: bool,
    lift: bool,
    corrected: bool,
    port: bool | None = None,
) -> dict:
    """One row of `replay.jsonl`: PPAM's own verdicts (`ppam_*`) and the port's (`port_*`). The
    port's pass is by default the opposite of PPAM's as-measured one, so a column that read it
    would show."""
    return {
        "llm": llm,
        "scenario": scenario,
        "trial_ix": ix,
        "ppam_as_measured": measured,
        "ppam_946": measured or parser,
        "ppam_deployment_lift": lift,
        "port_pass": (not measured) if port is None else port,
        "port_pass_corrected": corrected,
    }


def glm_replay() -> list[dict]:
    """PPAM's glm-4.7-flash in two scenarios of four trials each, and a model of no interest.
    D2: as measured 1, after the parser layer 2, after the deployment lift 3, corrected 2 (3 with
    the lift). P4: 2, 2, 2, corrected 3 (3 with the lift)."""
    d2 = [
        dict(measured=True, parser=False, lift=False, corrected=True),
        dict(measured=False, parser=True, lift=False, corrected=True),
        dict(measured=False, parser=False, lift=True, corrected=False),
        dict(measured=False, parser=False, lift=False, corrected=False),
    ]
    p4 = [
        dict(measured=True, parser=False, lift=False, corrected=True),
        dict(measured=True, parser=False, lift=False, corrected=True),
        dict(measured=False, parser=False, lift=False, corrected=True),
        dict(measured=False, parser=False, lift=False, corrected=False),
    ]
    rows = [replay_row("glm-4.7-flash", "D2", i, **kw) for i, kw in enumerate(d2)]
    rows += [replay_row("glm-4.7-flash", "P4", i, **kw) for i, kw in enumerate(p4)]
    rows += [  # another model of PPAM's run: never in glm47's arm
        replay_row("devstral-2-123b", "D2", i, measured=True, parser=False, lift=False,
                   corrected=True)
        for i in range(4)
    ]  # fmt: skip
    return rows


def put_rerun(root: Path, config: str = "glm47") -> None:
    """The re-run of `config` in PP-D2 and PP-P4, four trials each, on both servers: the snapshot
    through a checkout, the mature server in process (on the tree the tests name)."""
    snap = [
        *(rec(config, "PP-D2", i, o, SNAPSHOT_COMMIT, corrected=o == "PASS")
          for i, o in enumerate(["PASS", "PASS", "FAIL", "FAIL"])),
        *(rec(config, "PP-P4", i, o, SNAPSHOT_COMMIT, corrected=c)
          for i, (o, c) in enumerate(
              [("PASS", True), ("FAIL", True), ("FAIL", False), ("FAIL", False)])),
    ]  # fmt: skip
    mature = [
        *(rec(config, "PP-D2", i, "PASS", None, corrected=True) for i in range(4)),
        *(rec(config, "PP-P4", i, o, None, corrected=c)
          for i, (o, c) in enumerate(
              [("PASS", True), ("PASS", True), ("PASS", True), ("FAIL", False)])),
    ]  # fmt: skip
    put(root, f"ppam-c-snapshot-{config}", snap)
    put(root, f"ppam-c-{config}", mature, passes(MATURE))


def build(root: Path, configs: list[str], replay: list[dict], tree: str = TREE) -> str:
    return phasec.build(root, configs, replay, {}, tree)


# --- PPAM's arm ---------------------------------------------------------------------------------


def test_ppams_arm_is_ppams_own_verdicts_and_never_the_ports() -> None:
    """The figures of PPAM's cleaned run (as measured, after the parser-bug layer, after the
    deployment lift) are the stored records' own, per model. The port's verdict reads D1 as a
    fail whatever the answer (design/21), so no column of the arm is it."""
    arm = phasec.collect(Path("/nonexistent"), "glm47", glm_replay(), {})["ppam"]
    assert arm.present and arm.total() == 8 and arm.server == "08e201b"
    assert arm.run_ids == [f"{phasec.PPAM_RUN} (glm-4.7-flash)"]
    assert [arm.count(k, "PP-D2") for k in ("measured", "reader", "deployment")] == [1, 2, 3]
    assert [arm.count(k, "PP-P4") for k in ("measured", "reader", "deployment")] == [2, 2, 2]
    assert arm.count("deterministic") == arm.count("measured") == 3  # PPAM had no judge
    assert (arm.count("corrected"), arm.count("corrected_deployment")) == (5, 6)
    assert arm.count("judged") == 8 and arm.count("needs_review") == 0
    # the port said the opposite of PPAM's as-measured verdict in every row, and none of it counted
    port = sum(r["port_pass"] for r in glm_replay() if r["llm"] == "glm-4.7-flash")
    assert port == 5 and arm.count("measured") != port


def test_ppams_work_done_is_unknown_where_its_replay_cannot_tell() -> None:
    """A replay row keeps neither calls nor the federation axis: D2 has no axis, so its two
    corrected PASSes are told; P4's three are not. A rule that cannot be met is not done."""
    arm = phasec.collect(Path("/nonexistent"), "glm47", glm_replay(), {})["ppam"]
    assert (arm.count("done", "PP-D2"), arm.count("done_unknown", "PP-D2")) == (2, 0)
    assert (arm.count("done", "PP-P4"), arm.count("done_unknown", "PP-P4")) == (0, 3)
    row = replay_row("glm-4.7-flash", "A5", 0, measured=True, parser=False, lift=False,
                     corrected=True)  # fmt: skip
    unmeetable = phasec.ppam_layers({**row, "corrected_rule_unmeetable": True})
    assert (unmeetable["done"], unmeetable["done_unknown"]) == (False, False)
    a1 = phasec.ppam_layers({**row, "scenario": "A1"})
    assert (a1["done"], a1["done_unknown"]) == (False, True)


def test_the_names_of_ppams_models_are_those_of_its_own_registry() -> None:
    """A name that is not PPAM's own would leave a config with no PPAM arm."""
    assert set(phasec.PPAM_MODELS.values()) <= set(PER_LLM_SPACE)
    assert set(phasec.PPAM_MODELS) == {"glm47", "granite41", "devstral2", "gemma"}


def test_a_replay_is_read_from_its_directory_or_its_file(tmp_path: Path) -> None:
    rows = glm_replay()
    out = tmp_path / "replay"
    out.mkdir()
    (out / "replay.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows) + "\n")
    assert phasec.read_replay(out) == rows == phasec.read_replay(out / "replay.jsonl")


# --- the three arms -----------------------------------------------------------------------------


def test_the_three_arms_side_by_side_and_what_each_difference_separates(tmp_path: Path) -> None:
    put_rerun(tmp_path)
    out = build(tmp_path, ["glm47"], glm_replay())
    # the summary: PPAM's last layer (+ deployment lift), then the corrected + deployment lift,
    # for ppam, c-snapshot, c, then c-snapshot - ppam, c - c-snapshot and c - ppam
    row = cells(out, "| glm47 |")
    assert row[1:13] == [
        "5/8",
        "3/8",
        "7/8",
        "-2",
        "+4",
        "+2",
        "6/8",
        "4/8",
        "7/8",
        "-2",
        "+3",
        "+1",
    ]
    assert row[13:] == ["2/8 (3 unknown)", "4/8", "7/8"]  # work done, per arm
    # the config's layers, per arm
    ppam = cells(out, "| PPAM's run (SPICE")
    assert ppam[1:4] == [f"{phasec.PPAM_RUN} (glm-4.7-flash)", "08e201b", "8"]
    assert ppam[6:] == ["3/8", "3/8", "4/8", "5/8", "5/8", "6/8", "2/8 (3 unknown)"]
    snap = cells(out, "| snapshot, 08e201b (validation")
    assert snap[1:4] == ["ppam-c-snapshot-glm47", SNAPSHOT_COMMIT[:10], "8"]
    assert snap[6:] == ["3/8", "3/8", "3/8", "3/8", "4/8", "4/8", "4/8"]
    mature = cells(out, "| mature server (validation")
    assert mature[1] == "ppam-c-glm47"
    assert mature[2] == f"in-process {MATURE[:10]}, onedata_mcp/ {TREE[:10]}"
    assert mature[6:] == ["7/8", "7/8", "7/8", "7/8", "7/8", "7/8", "7/8"]
    # the differences, labelled by what they separate
    fed = cells(out, "| c-snapshot - ppam (the federation)")
    assert fed[6:] == ["0", "0", "-1", "-2", "-1", "-2", "?"]
    srv = cells(out, "| c - c-snapshot (the server)")
    assert srv[6:] == ["+4", "+4", "+4", "+4", "+3", "+3", "+3"]
    both = cells(out, "| c - ppam (both)")
    assert both[6:] == ["+4", "+4", "+3", "+2", "+2", "+1", "?"]
    # per scenario, PPAM's layers: as measured / + reader fixes / + deployment lift, then the
    # change in the last, in the order ppam, c-snapshot, c, c-snapshot - ppam, c - c-snapshot,
    # c - ppam
    d2 = cells(out, "| PP-D2 ")
    assert d2[1:] == ["1 / 2 / 3 of 4", "2 / 2 / 2 of 4", "4 / 4 / 4 of 4", "-1", "+2", "+1"]
    p4 = cells(out, "| PP-P4 ")
    assert p4[1:] == ["2 / 2 / 2 of 4", "1 / 1 / 1 of 4", "3 / 3 / 3 of 4", "-1", "+2", "+1"]
    # ... and the corrected layer's: corrected / corrected + deployment lift
    corrected = [x for x in out.splitlines() if x.startswith("| PP-D2 ")][1]
    assert [c.strip() for c in corrected.strip("|").split("|")][1:] == [
        "2 / 3 of 4", "2 / 2 of 4", "4 / 4 of 4", "-1", "+2", "+1",
    ]  # fmt: skip
    # a scenario no arm has a trial of is "-", never 0 of 0
    assert set(cells(out, "| PP-A1 ")[1:]) == {"-"}


def test_the_replay_of_another_model_is_never_in_a_configs_arm(tmp_path: Path) -> None:
    put_rerun(tmp_path)
    arms = phasec.collect(tmp_path, "glm47", glm_replay(), {}, TREE)
    assert arms["ppam"].total() == 8  # not the 4 devstral rows too
    devstral = phasec.collect(tmp_path, "devstral2", glm_replay(), {}, TREE)["ppam"]
    assert devstral.total() == 4 and devstral.count("measured") == 4
    assert not devstral.flags


def test_a_config_ppam_never_ran_has_no_ppam_arm_and_says_so(tmp_path: Path) -> None:
    put_rerun(tmp_path, "qwen4")
    arms = phasec.collect(tmp_path, "qwen4", glm_replay(), {}, TREE)
    assert not arms["ppam"].present and "qwen4 is no model of PPAM's run" in arms["ppam"].flags[0]
    assert arms["c"].present and arms["c-snapshot"].present
    out = build(tmp_path, ["qwen4"], glm_replay())
    assert cells(out, "| qwen4 |")[1] == "-"
    missing = phasec.collect(tmp_path, "granite41", [], {}, TREE)["ppam"]
    assert not missing.present and "make k2val-ppam-replay" in missing.flags[0]


# --- the mature arm and the tree it is told by --------------------------------------------------


def test_the_mature_arm_is_empty_and_flagged_until_a_tree_is_named(tmp_path: Path) -> None:
    """Phase C's plan names no tree until the mature server is merged: an in-process record is
    then in no arm, never counted as the mature server's, and the flag says how to name it."""
    put_rerun(tmp_path)
    arms = phasec.collect(tmp_path, "glm47", glm_replay(), {}, "")
    assert not arms["c"].present and arms["c-snapshot"].present  # the snapshot needs no tree
    (flag,) = arms["c"].flags
    assert flag.startswith("MISLABELLED: 8 record(s) of ppam-c-glm47 name another server")
    assert f"in-process:{TREE[:10]}" in flag and "--tree <tree>" in flag
    out = build(tmp_path, ["glm47"], glm_replay(), tree="")
    assert "(not named: the c arm is empty)" in out and "### Flags" in out
    assert cells(out, "| glm47 |")[3] == "-"
    # the same records with the tree named are counted
    named = phasec.collect(tmp_path, "glm47", glm_replay(), {}, TREE)["c"]
    assert named.present and named.total() == 8 and not named.flags


def test_a_record_of_another_tree_is_not_the_mature_servers(tmp_path: Path) -> None:
    put_rerun(tmp_path)
    arms = phasec.collect(tmp_path, "glm47", glm_replay(), {}, OTHER_TREE)
    assert not arms["c"].present
    assert f"in-process:{TREE[:10]}" in arms["c"].flags[0]


def test_the_arm_is_the_records_own_server_never_its_directorys(tmp_path: Path) -> None:
    """A record in `ppam-c-glm47` that names master's checkout, and one in the snapshot's
    directory that names master's, are left out and listed."""
    put(tmp_path, "ppam-c-glm47", [rec("glm47", "PP-D2", 0, "PASS", MASTER_COMMIT)], passes(MATURE))
    put(tmp_path, "ppam-c-snapshot-glm47", [rec("glm47", "PP-D2", 0, "PASS", MASTER_COMMIT)])
    arms = phasec.collect(tmp_path, "glm47", [], {}, TREE)
    assert not arms["c"].present and not arms["c-snapshot"].present
    assert (
        "MISLABELLED: 1 record(s) of ppam-c-glm47 name another server (master)"
        in (arms["c"].flags[0])
    )
    assert "ppam-c-snapshot-glm47" in arms["c-snapshot"].flags[0]


def test_a_mixed_pass_of_the_mature_arm_is_flagged(tmp_path: Path) -> None:
    put_rerun(tmp_path)
    meta = passes(MATURE, "8" * 40)  # a resume at another harness commit, the same tree
    (tmp_path / "ppam-c-glm47" / "run.json").write_text(json.dumps(meta))
    arm = phasec.collect(tmp_path, "glm47", [], {}, TREE)["c"]
    assert arm.present and any("MIXED PASSES: harness commits" in f for f in arm.flags)


# --- a config measured before the plan's tree moved -----------------------------------------------

EARLIER_TREE = "6" * 40
GEMMA_TREE = "788cb3d3c67950707f00453591f655d5d4190872"  # round-c.toml's `measured_trees`


def put_gemma(root: Path, tree: str) -> None:
    rows = [rec("gemma", "PP-D2", 0, "PASS", None, corrected=True)]
    put(root, "ppam-c-gemma", rows, passes(MATURE, trees=(tree,)))


def section(out: str, config: str) -> str:
    return out[out.index(f"\n## {config}") :].split("\n## ", 2)[1]


def test_each_config_is_read_on_the_tree_it_was_measured_on_and_says_which(
    tmp_path: Path,
) -> None:
    put_gemma(tmp_path, EARLIER_TREE)
    put_rerun(tmp_path)  # glm47, on TREE
    out = phasec.build(tmp_path, ["gemma", "glm47"], [], {}, TREE, {"gemma": EARLIER_TREE})
    for config, tree in (("gemma", EARLIER_TREE), ("glm47", TREE)):
        mature = cells(section(out, config), "| mature server (validation")
        assert mature[1:3] == [
            f"ppam-c-{config}",
            f"in-process {MATURE[:10]}, onedata_mcp/ {tree[:10]}",
        ]
    assert f"Measured on an earlier tree: gemma on {EARLIER_TREE}." in out
    assert "MISLABELLED" not in out


def test_a_configs_earlier_tree_is_no_other_configs(tmp_path: Path) -> None:
    put_gemma(tmp_path, TREE)
    rows = [rec("glm47", "PP-D2", 0, "PASS", None, corrected=True)]
    put(tmp_path, "ppam-c-glm47", rows, passes(MATURE, trees=(EARLIER_TREE,)))
    out = phasec.build(tmp_path, ["gemma", "glm47"], [], {}, TREE, {"gemma": EARLIER_TREE})
    # glm47's record on gemma's earlier tree is in no arm, and so is gemma's on the plan's
    assert "1 record(s) of ppam-c-glm47 name another server" in out
    assert "1 record(s) of ppam-c-gemma name another server" in out


def test_the_command_line_takes_the_plans_trees_unless_it_is_given_one(
    tmp_path: Path, capsys
) -> None:
    """With the real plan: gemma's records on the earlier server and glm47's on the present one
    are both found with no `--tree`; a tree given is the tree of every config."""
    present = phaseb_plan.load(phasec.PLAN).server_tree
    put_gemma(tmp_path, GEMMA_TREE)
    rows = [rec("glm47", "PP-D2", 0, "PASS", None, corrected=True)]
    put(tmp_path, "ppam-c-glm47", rows, passes(MATURE, trees=(present,)))
    (tmp_path / "replay.jsonl").write_text("")
    args = ["report", "--root", str(tmp_path), "--replay", str(tmp_path / "replay.jsonl")]

    assert phasec.main(args) == 0
    out = capsys.readouterr().out
    assert "MISLABELLED" not in out and f"gemma on {GEMMA_TREE}" in out

    assert phasec.main([*args, "--tree", present]) == 0
    out = capsys.readouterr().out
    assert "1 record(s) of ppam-c-gemma name another server" in out
    assert "Measured on an earlier tree" not in out


def test_a_model_of_the_plan_that_ppam_never_ran_is_found_under_the_root(tmp_path: Path) -> None:
    for config in ("lfm3", "gemma", "qwen4"):
        put_rerun(tmp_path, config)
    assert phasec.configs_found(tmp_path) == ["gemma", "lfm3"]  # qwen4 is in no plan of phase C
    arms = phasec.collect(tmp_path, "lfm3", [], {}, TREE)
    assert arms["c"].present and arms["c-snapshot"].present and not arms["ppam"].present


# --- the snapshot arm's two run names -----------------------------------------------------------


def test_phase_as_snapshot_run_stands_in_when_phase_c_has_none(tmp_path: Path) -> None:
    """Gemma's snapshot arm was measured in phase A (`ppam-snapshot-gemma`: the same server,
    federation and config), so a `ppam-c-snapshot-gemma` is optional (design/23)."""
    rows = [rec("gemma", "PP-D2", i, "PASS", SNAPSHOT_COMMIT, corrected=True) for i in range(2)]
    put(tmp_path, "ppam-snapshot-gemma", rows)
    arm = phasec.collect(tmp_path, "gemma", [], {}, TREE)["c-snapshot"]
    assert arm.present and arm.run_ids == ["ppam-snapshot-gemma"] and arm.total() == 2


def test_phase_cs_own_snapshot_run_comes_first_and_the_other_is_not_counted(
    tmp_path: Path,
) -> None:
    both = [rec("gemma", "PP-D2", 0, "PASS", SNAPSHOT_COMMIT, corrected=True)]
    put(tmp_path, "ppam-c-snapshot-gemma", both)
    put(tmp_path, "ppam-snapshot-gemma", [*both, rec("gemma", "PP-D2", 1, "FAIL", SNAPSHOT_COMMIT)])
    arm = phasec.collect(tmp_path, "gemma", [], {}, TREE)["c-snapshot"]
    assert arm.run_ids == ["ppam-c-snapshot-gemma"] and arm.total() == 1
    assert arm.flags == ["ppam-snapshot-gemma also holds 2 c-snapshot record(s): not counted"]


# --- the command line, the plan and make -------------------------------------------------------


def test_the_command_line_writes_the_report(tmp_path: Path, capsys, monkeypatch) -> None:
    monkeypatch.setattr(phasec, "plan_tree", lambda: "")  # the plan names no tree yet
    put_rerun(tmp_path / "root")
    replay = tmp_path / "replay"
    replay.mkdir()
    (replay / "replay.jsonl").write_text("".join(json.dumps(r) + "\n" for r in glm_replay()))
    out = tmp_path / "report.md"
    args = ["report", "--root", str(tmp_path / "root"), "--replay", str(replay)]
    assert phasec.main([*args, "--tree", TREE, "--out", str(out)]) == 0
    text = out.read_text()
    assert text.startswith("# Phase C: PPAM's models against the mature server")
    assert cells(text, "| glm47 |")[1:4] == ["5/8", "3/8", "7/8"]
    assert f"-> {out}" in capsys.readouterr().out
    # no --config: the configs with a run under the root; a bare run with no tree names the gap
    assert "## glm47 (PPAM's glm-4.7-flash)" in text and "## gemma" not in text
    assert phasec.main(args) == 0
    assert "(not named: the c arm is empty)" in capsys.readouterr().out
    assert phasec.configs_found(tmp_path / "root") == ["glm47"]
    assert phasec.configs_found(tmp_path / "none") == []


def test_a_replay_that_cannot_be_read_is_refused(tmp_path: Path, capsys) -> None:
    root = ["report", "--root", str(tmp_path), "--replay"]
    assert phasec.main([*root, str(tmp_path / "x")]) == 2
    assert "no readable replay" in capsys.readouterr().err
    (tmp_path / "bad.jsonl").write_text("{not json\n")
    assert phasec.main([*root, str(tmp_path / "bad.jsonl")]) == 2


def test_no_config_found_says_so(tmp_path: Path) -> None:
    assert "No config: no ppam-c-<config> run under the root" in build(tmp_path, [], [])


def test_the_tree_defaults_to_phase_cs_plan_and_is_empty_without_one(monkeypatch) -> None:
    """The plan's `server_tree` names the mature server, batch 10's merge (design/30); empty, the
    queue does not start and the report counts no mature arm, so filling it in is the one edit
    that lets both."""
    plan = phaseb_plan.load(phasec.PLAN)
    assert phasec.plan_tree() == plan.server_tree
    monkeypatch.setattr(
        phaseb_plan, "load", lambda key: dataclasses.replace(plan, server_tree=TREE)
    )
    assert phasec.plan_tree() == TREE

    def missing(key):
        raise phaseb_plan.PlanError("no plan")

    monkeypatch.setattr(phaseb_plan, "load", missing)
    assert phasec.plan_tree() == ""


def test_make_has_the_phase_c_targets() -> None:
    def make(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["make", "-n", "--no-print-directory", *args], capture_output=True, text=True, cwd=REPO
        )

    q = make("k2val-phasec-queue", "K2VAL_QUEUE_LANE=glm47", "K2VAL_QUEUE_DRY_RUN=1")
    assert q.returncode == 0 and "phaseb_queue.sh --round c" in q.stdout
    assert "--lane glm47" in q.stdout and "--dry-run" in q.stdout
    bare = make("k2val-phasec-queue")
    assert "--round c" in bare.stdout and "--lane" not in bare.stdout
    r = make(
        "k2val-phasec-report", "K2VAL_ARTEFACT_ROOT=/r", "PPAM_REPLAY_OUT=/p",
        "PHASEC_CONFIGS=glm47,gemma", "PHASEC_TREE=abc", "PPAM_CLASSIFIED=a.json b.json",
        "PHASEC_REPORT_OUT=o.md",
    )  # fmt: skip
    assert r.returncode == 0
    flat = " ".join(r.stdout.replace("\\\n", " ").split())  # one line, the continuations joined
    assert "phasec report --root /r --replay /p --config glm47,gemma" in flat
    assert "--tree abc --classified a.json --classified b.json --out o.md" in flat
    plain = " ".join(make("k2val-phasec-report").stdout.replace("\\\n", " ").split())
    assert "--root artefacts/k2val --replay artefacts/k2val/ppam-replay" in plain
    assert "--tree" not in plain and "--config" not in plain and "--out" not in plain
