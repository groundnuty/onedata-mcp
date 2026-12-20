"""Phase B, round 1's report and record check (`benchmark.k2val.phaseb`), over fake records. No
network, no model."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from benchmark.k2val import phaseb, ppam_report, run

SNAP = phaseb.SNAPSHOT_COMMIT
MAST = phaseb.MASTER_COMMIT
ROUND = "f4d6b5842f15ba31aed49528dea98ded902c228e"
OTHER = "1" * 40


def rec(
    config: str,
    sid: str,
    ix: int,
    outcome: str,
    commit: str | None,
    *,
    corrected: bool | None = None,
    answer: str = "x",
    reading: dict | None = None,
) -> dict:
    """One stored trial. `corrected` is what the corrected layer will say (the readers are patched
    below: fake records carry no oracle context to read again)."""
    row = {
        "run_id": "r",
        "llm_name": config,
        "scenario_id": sid,
        "trial_ix": ix,
        "trial_id": f"{config}-{sid}-{ix}-{(commit or 'b1')[:6]}",
        "outcome": outcome,
        "final_answer": answer,
        "oracle_federation_pass": None,
        "server_under_test": {"commit": commit} if commit else None,
        "_corrected": corrected,
    }
    if reading:
        row["answer_reading"] = reading
    return row


def put(root: Path, run_id: str, rows: list[dict], meta: dict | None = None) -> Path:
    d = root / run_id
    d.mkdir(parents=True)
    by_file: dict[str, list[dict]] = {}
    for r in rows:
        by_file.setdefault(f"{r['llm_name']}__{r['scenario_id']}.jsonl", []).append(r)
    for name, lines in by_file.items():
        (d / name).write_text("".join(json.dumps(r) + "\n" for r in lines))
    if meta is not None:
        (d / "run.json").write_text(json.dumps(meta))
    return d


TREE = "8" * 40


def passes(
    *commits: str, dirty: bool = False, checkout: bool = False, trees: tuple[str, ...] = ()
) -> dict:
    ps = [
        {
            "started_at": float(i),
            "harness": {"commit": c, "dirty": dirty},
            "server_under_test": {"commit": c} if checkout else None,
            "in_process_server": {
                "kind": "in_process",
                "commit": c,
                "onedata_mcp_tree": trees[i] if trees else TREE,
                "dirty": dirty,
            },
        }
        for i, c in enumerate(commits)
    ]
    return {**ps[-1], "passes": ps}


def without_in_process_record(meta: dict) -> dict:
    meta["passes"][0]["in_process_server"] = None
    return {**meta, "in_process_server": None}


@pytest.fixture(autouse=True)
def corrected_from_the_record(monkeypatch) -> None:
    """The corrected layer reads a stored trial's oracle context again; a fake record has none."""
    monkeypatch.setattr(ppam_report, "corrected_pass", lambda row: row.get("_corrected"))


def cells(out: str, start: str) -> list[str]:
    line = next(x for x in out.splitlines() if x.startswith(start))
    return [c.strip() for c in line.strip("|").split("|")]


def three_arms(root: Path) -> None:
    """glm: PP-D2 and PP-P4, four trials each, on the three servers (the master directory also
    holds one record that names the snapshot's server)."""
    snap = [
        *(
            rec("glm", "PP-D2", i, o, SNAP, corrected=o == "PASS")
            for i, o in enumerate(["PASS", "PASS", "FAIL", "FAIL"])
        ),
        *(
            rec("glm", "PP-P4", i, o, SNAP, corrected=c)
            for i, (o, c) in enumerate(
                [("FAIL", False), ("FAIL", True), ("PASS", True), ("FAIL", False)]
            )
        ),
    ]
    mast = [
        *(
            rec("glm", "PP-D2", i, o, MAST, corrected=o == "PASS")
            for i, o in enumerate(["PASS", "FAIL", "FAIL", "FAIL"])
        ),
        *(
            rec("glm", "PP-P4", i, o, MAST, corrected=c)
            for i, (o, c) in enumerate(
                [("FAIL", True), ("FAIL", True), ("FAIL", False), ("FAIL", False)]
            )
        ),
        rec("glm", "PP-A1", 0, "PASS", SNAP, corrected=True),  # the master directory's stray
    ]
    b1 = [
        *(
            rec("glm", "PP-D2", i, o, None, corrected=o == "PASS")
            for i, o in enumerate(["PASS", "PASS", "PASS", "FAIL"])
        ),
        *(
            rec("glm", "PP-P4", i, o, None, corrected=c)
            for i, (o, c) in enumerate(
                [("PASS", True), ("FAIL", True), ("FAIL", True), ("PASS", True)]
            )
        ),
    ]
    put(root, "ppam-snapshot-glm", snap)
    put(root, "ppam-master-glm", mast)
    put(root, "ppam-b1-glm", b1, passes(ROUND))


def test_the_three_arms_side_by_side_in_ppams_layers_and_the_corrected_one(tmp_path: Path) -> None:
    three_arms(tmp_path)
    out = phaseb.build(tmp_path, ["glm"], {})
    # the summary: PPAM's last layer (+ deployment lift) then the corrected + deployment lift,
    # for snapshot, master, b1 and the two differences
    row = cells(out, "| glm |")
    assert row[1:] == ["3/8", "1/8", "5/8", "+2", "+4", "4/8", "3/8", "7/8", "+3", "+4"]
    # the layers of the config, per arm; the improved server's difference to each phase-A arm
    snap_row = cells(out, "| snapshot (PPAM's server) | ppam-snapshot-glm")
    assert snap_row[1:4] == ["ppam-snapshot-glm", SNAP[:10], "8"]
    assert snap_row[6:] == ["3/8", "3/8", "3/8", "3/8", "4/8", "4/8"]
    b1_row = cells(out, "| b1 (the improved server) | ppam-b1-glm")
    assert b1_row[2] == f"in-process {ROUND[:10]}, onedata_mcp/ {'8' * 10}"
    assert b1_row[6:] == ["5/8", "5/8", "5/8", "5/8", "7/8", "7/8"]
    assert cells(out, "| b1 - master |")[6:] == ["+4"] * 6
    assert cells(out, "| b1 - snapshot |")[6:] == ["+2", "+2", "+2", "+2", "+3", "+3"]
    # per scenario, PPAM's layers: as measured / + reader fixes / + deployment lift, then the
    # change against the snapshot and the master in the last
    d2 = cells(out, "| PP-D2 ")
    assert d2[1:] == ["2 / 2 / 2 of 4", "1 / 1 / 1 of 4", "3 / 3 / 3 of 4", "+1", "+2"]
    # ... and the corrected layer's
    corrected = [x for x in out.splitlines() if x.startswith("| PP-D2 ")][1]
    assert [c.strip() for c in corrected.strip("|").split("|")][1:] == [
        "2 / 2 of 4",
        "1 / 1 of 4",
        "3 / 3 of 4",
        "+1",
        "+2",
    ]
    # a scenario an arm has no trial of is "-", never 0 of 0
    assert cells(out, "| PP-A1 ")[1:3] == ["-", "-"]


def test_p4_as_measured_beside_corrected_for_each_arm(tmp_path: Path) -> None:
    three_arms(tmp_path)
    out = phaseb.build(tmp_path, ["glm"], {})
    p4 = out[out.index("### P4") :]
    # trials, as measured, deterministic (PPAM's oracle), corrected, corrected - deterministic
    assert cells(p4, "| snapshot (PPAM's server)")[1:] == ["4", "1/4", "1/4", "2/4", "+1"]
    assert cells(p4, "| master (c5a47c4)")[1:] == ["4", "0/4", "0/4", "2/4", "+2"]
    assert cells(p4, "| b1 (the improved server)")[1:] == ["4", "2/4", "2/4", "4/4", "+2"]


def test_a_record_that_names_another_server_is_left_out_and_listed(tmp_path: Path) -> None:
    three_arms(tmp_path)
    out = phaseb.build(tmp_path, ["glm"], {})
    assert "MISLABELLED: 1 record(s) of ppam-master-glm name another server (snapshot)" in out
    # it is in no arm: the master has its 8 trials, not 9
    assert cells(out, "| master (c5a47c4) | ppam-master-glm")[3] == "8"
    assert cells(out, "| PP-A1 ")[1] == "-"  # the stray was PP-A1's only record
    arms = phaseb.collect(tmp_path, "glm", {})
    assert arms["snapshot"].total() == 8 and arms["master"].total() == 8


def test_a_missing_b1_arm_shows_as_not_run(tmp_path: Path) -> None:
    put(tmp_path, "ppam-snapshot-glm", [rec("glm", "PP-D2", 0, "PASS", SNAP)])
    put(tmp_path, "ppam-master-glm", [rec("glm", "PP-D2", 0, "FAIL", MAST)])
    out = phaseb.build(tmp_path, ["glm"], {})
    assert "| b1 (the improved server) | not run |" in out
    assert cells(out, "| b1 - master |")[6:] == ["-"] * 6
    assert cells(out, "| glm |")[3] == "-"


def test_the_hpc_configs_are_read_from_the_runs_phase_a_shared(tmp_path: Path) -> None:
    for name, commit in (("snapshot", SNAP), ("master", MAST)):
        rows = [rec(c, "PP-D2", i, "PASS", commit) for c in ("qwen4", "nanbeige") for i in range(2)]
        put(tmp_path, f"ppam-{name}-newmodels", rows)
    put(tmp_path, "ppam-b1-qwen4", [rec("qwen4", "PP-D2", 0, "PASS", None)], passes(ROUND))
    out = phaseb.build(tmp_path, phaseb.b1_configs(tmp_path), {})
    assert phaseb.b1_configs(tmp_path) == ["qwen4"]
    # the config's own records only: two of the four in the shared directory
    assert cells(out, "| snapshot (PPAM's server) | ppam-snapshot-newmodels")[3] == "2"
    assert cells(out, "| b1 (the improved server) | ppam-b1-qwen4")[3] == "1"


def test_a_run_made_of_mixed_passes_or_not_in_process_is_flagged(tmp_path: Path) -> None:
    rows = [rec("glm", "PP-D2", 0, "PASS", None)]
    put(tmp_path, "ppam-b1-glm", rows, passes(ROUND, OTHER))
    out = phaseb.build(tmp_path, ["glm"], {})
    assert f"MIXED PASSES: harness commits {ROUND[:10]}, {OTHER[:10]}" in out
    assert f"in-process {ROUND[:10]}+{OTHER[:10]}" in out
    put(
        tmp_path,
        "ppam-b1-gemma",
        [rec("gemma", "PP-D2", 0, "PASS", None)],
        passes(ROUND, checkout=True, dirty=True),
    )
    out = phaseb.build(tmp_path, ["gemma"], {})
    assert "ran against a server checkout, not in process" in out
    assert "ran with a dirty harness" in out


def test_open_needs_review_and_the_judged_count_show_per_arm(tmp_path: Path) -> None:
    rows = [
        rec("glm", "PP-D2", 0, "NEEDS_REVIEW", None),
        rec("glm", "PP-D2", 1, "PASS", None),
        rec("glm", "PP-D2", 2, "NO_RESULT", None),
    ]
    put(tmp_path, "ppam-b1-glm", rows, passes(ROUND))
    out = phaseb.build(tmp_path, ["glm"], {})
    b1 = cells(out, "| b1 (the improved server) | ppam-b1-glm")
    assert b1[3:6] == ["3", "2", "1"]  # trials, judged, NEEDS_REVIEW open
    assert "Open NEEDS_REVIEW (1)" in out and "glm-PP-D2-0-b1" in out
    # a hand classification closes it
    closed = phaseb.build(
        tmp_path, ["glm"], {"glm-PP-D2-0-b1": {"layer": "reader", "outcome": "PASS"}}
    )
    assert "Open NEEDS_REVIEW" not in closed


def test_the_cli_reads_the_roots_b1_configs_and_merges_the_classification_files(
    tmp_path: Path, capsys
) -> None:
    three_arms(tmp_path)
    (tmp_path / "a.json").write_text(json.dumps({"x": {"layer": "tool"}}))
    (tmp_path / "b.json").write_text(json.dumps({"y": {"layer": "tool"}}))
    out_file = tmp_path / "report.md"
    rc = phaseb.main(
        [
            "report",
            "--root",
            str(tmp_path),
            "--classified",
            str(tmp_path / "a.json"),
            "--classified",
            str(tmp_path / "b.json"),
            "--out",
            str(out_file),
        ]
    )
    assert rc == 0 and "## glm" in out_file.read_text()
    assert phaseb._merge_classified(
        [str(tmp_path / "a.json"), str(tmp_path / "b.json")]
    ).keys() == {"x", "y"}
    assert phaseb.main(["report", "--root", str(tmp_path / "empty-root")]) == 0
    assert "No config" in capsys.readouterr().out


# --- the record check -------------------------------------------------------------------------


def test_the_check_accepts_an_in_process_run_on_the_tree_and_the_last_pass_at_the_commit(
    tmp_path: Path,
) -> None:
    d = put(tmp_path, "ppam-b1-glm", [], passes(ROUND, ROUND))
    ok, lines = phaseb.check_record(d, ROUND, TREE)
    assert ok and "2 pass(es), in process, onedata_mcp/ tree 888888888888" in lines[0]
    assert "the last at f4d6b5842f15" in lines[0]
    assert phaseb.check_record(d, ROUND[:12], TREE)[0]  # an abbreviated commit
    assert phaseb.check_record(d, None, TREE)[0]  # before a resume: no commit asked


# --- a harness fix between a run and its resume: a harness-only change, recorded and confirmed ---


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t",
         "-c", "commit.gpgsign=false", *args],
        check=True, capture_output=True, text=True,
    ).stdout.strip()  # fmt: skip


class History:
    """A throwaway harness history: `root`, then the round's commit (`round`), then a harness
    fix on it (`fix`), a dependency change on that (`dep`), and a harness change off `root` that
    does not descend from the round's commit (`side`). onedata_mcp/ is one tree throughout."""

    def __init__(self, tmp: Path) -> None:
        self.repo = tmp / "harness"
        (self.repo / "onedata_mcp").mkdir(parents=True)
        (self.repo / "onedata_mcp" / "a.py").write_text("x = 1\n")
        (self.repo / "pyproject.toml").write_text("[project]\nname = 'x'\n")
        git(self.repo, "init", "-q")
        self.root = self._commit("root", "harness.txt", "0")
        self.round = self._commit("round", "harness.txt", "1")
        self.fix = self._commit("fix", "harness.txt", "2")
        self.dep = self._commit("dep", "pyproject.toml", "[project]\nname = 'y'\n")
        git(self.repo, "checkout", "-q", self.root)
        self.side = self._commit("side", "harness.txt", "3")
        self.tree = git(self.repo, "rev-parse", f"{self.round}:onedata_mcp")

    def _commit(self, message: str, path: str, text: str) -> str:
        (self.repo / path).write_text(text)
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", message)
        return git(self.repo, "rev-parse", "HEAD")

    def meta(self, *commits: str, marked: tuple[int, ...] = (), base: str | None = None) -> dict:
        """The passes at these commits, the passes at `marked` (indexes) carrying the change the
        harness records from `base` (default the round's commit), as `run --harness-base` does."""
        meta = passes(*commits, trees=tuple(self.tree for _ in commits))
        for ix in marked:
            meta["passes"][ix]["harness_change"] = run.harness_change(
                base or self.round, commits[ix], self.repo
            )
        return meta


@pytest.fixture
def history(tmp_path: Path) -> History:
    return History(tmp_path)


def test_a_resume_after_a_harness_fix_is_fine_as_a_recorded_harness_only_change(
    tmp_path: Path, history: History
) -> None:
    """The round's runs resume from a harness fix: the earlier pass is at the round's commit, the
    pass just run at a commit that descends from it with onedata_mcp/ and the dependencies
    unchanged, and it says so; only the pass just run must be at the commit."""
    h = history
    d = put(tmp_path, "ppam-b1-glm", [], h.meta(h.round, h.fix, marked=(1,)))
    ok, lines = phaseb.check_record(d, h.fix, h.tree, h.round, repo=h.repo)
    assert ok, lines
    assert f"harness-only change(s) from the round's {h.round[:12]}: {h.fix[:12]}" in lines[0]
    assert phaseb.check_record(d, None, h.tree, h.round, repo=h.repo)[0]  # the pre-resume check
    assert phaseb.check_record(d, h.fix, h.tree, repo=h.repo)[0]  # base: the first pass's
    assert not phaseb.check_record(d, h.round, h.tree, h.round, repo=h.repo)[0]  # last not at it
    # a later pass back at the round's commit is the round's server too
    back = put(tmp_path, "ppam-b1-gemma", [], h.meta(h.round, h.fix, h.round, marked=(1,)))
    assert phaseb.check_record(back, h.round, h.tree, h.round, repo=h.repo)[0]


@pytest.mark.parametrize(
    ("case", "why"),
    [
        ("not recorded", "records no harness-only change from it"),
        ("recorded from another base", "records no harness-only change from it"),
        ("a dependency changed", "changes the server against"),
        ("off the round's line", "does not descend from"),
    ],
)
def test_a_pass_at_another_commit_that_is_no_recorded_harness_only_change_fails(
    tmp_path: Path, history: History, case: str, why: str
) -> None:
    h = history
    if case == "not recorded":
        meta = h.meta(h.round, h.fix)
    elif case == "recorded from another base":
        meta = h.meta(h.round, h.fix, marked=(1,), base=h.root)
    else:  # a forged claim: the pass says harness-only, git says otherwise
        at = h.dep if case == "a dependency changed" else h.side
        meta = h.meta(h.round, at)
        meta["passes"][1]["harness_change"] = {"from": h.round, "to": at, "harness_only": True}
    d = put(tmp_path, "ppam-b1-glm", [], meta)
    ok, lines = phaseb.check_record(d, None, h.tree, h.round, repo=h.repo)
    assert not ok and any(why in line for line in lines), lines
    if case == "a dependency changed":
        assert any("pyproject.toml" in line for line in lines), lines


def test_the_report_notes_a_recorded_harness_only_change_and_flags_any_other(
    tmp_path: Path, history: History
) -> None:
    h = history
    rows = [rec("glm", "PP-D2", 0, "PASS", None)]
    put(tmp_path, "ppam-b1-glm", rows, h.meta(h.round, h.fix, marked=(1,)))
    out = phaseb.build(tmp_path, ["glm"], {})
    assert "harness-only change between passes (the same onedata_mcp/ tree): " in out
    assert f"{h.round[:10]} -> {h.fix[:10]}" in out and "MIXED PASSES" not in out
    put(tmp_path, "ppam-b1-gemma", [rec("gemma", "PP-D2", 0, "PASS", None)], h.meta(h.round, h.fix))
    assert "MIXED PASSES: harness commits" in phaseb.build(tmp_path, ["gemma"], {})


def test_the_harness_records_how_it_differs_from_the_rounds_commit(history: History) -> None:
    h = history
    same = run.harness_change(h.round, h.round, h.repo)
    assert same is not None and same["harness_only"] and same["from"] == same["to"] == h.round
    fix = run.harness_change(h.round[:12], h.fix, h.repo)
    assert fix == {
        "from": h.round,
        "to": h.fix,
        "descends": True,
        "server_paths_changed": [],
        "harness_only": True,
    }
    dep = run.harness_change(h.round, h.dep, h.repo)
    assert dep is not None and dep["server_paths_changed"] == ["pyproject.toml"]
    assert not dep["harness_only"]
    side = run.harness_change(h.round, h.side, h.repo)
    assert side is not None and not side["descends"] and not side["harness_only"]
    assert run.harness_change("0" * 40, h.fix, h.repo) is None  # no such commit


@pytest.mark.parametrize(
    ("at", "dirty", "why"),
    [
        ("round", False, None),
        ("fix", False, None),
        ("fix", True, "the harness checkout has changes"),
        ("dep", False, "changes the server against the round's commit"),
        ("side", False, "does not descend from the round's commit"),
    ],
)
def test_a_run_given_the_rounds_commit_starts_only_as_a_harness_only_change(
    history: History, at: str, dirty: bool, why: str | None
) -> None:
    h = history
    harness = {"commit": getattr(h, at), "dirty": dirty}
    change, problem = run.harness_base_problem(h.round, harness, h.repo)
    if why is None:
        assert problem is None and change is not None and change["harness_only"]
    else:
        assert problem is not None and why in problem


def test_a_resumed_runs_passes_keep_each_harness_change() -> None:
    first = {"started_at": 1.0, "harness": {"commit": "a"}, "in_process_server": {}}
    change = {"from": "a", "to": "b", "harness_only": True}
    new = {"started_at": 2.0, "harness": {"commit": "b"}, "harness_change": change}
    merged = run._merge_meta(first, new)
    assert [p.get("harness_change") for p in merged["passes"]] == [None, change]


@pytest.mark.parametrize(
    ("meta", "commit", "why"),
    [
        (passes(ROUND, OTHER), ROUND, "pass 2 of 2: harness commit 111111111111, not f4d6b5842f15"),
        (
            passes(ROUND, trees=("7" * 40,)),
            ROUND,
            "tree 777777777777, not the round's 888888888888",
        ),
        (
            passes(ROUND, ROUND, trees=("7" * 40, TREE)),
            ROUND,
            "pass 1 of 2: onedata_mcp/ tree 777777777777",
        ),
        (passes(ROUND, checkout=True), ROUND, "ran against a server checkout, not in process"),
        (passes(ROUND, dirty=True), ROUND, "the harness had changes"),
        (without_in_process_record(passes(ROUND)), ROUND, "no in_process_server record"),
    ],
)
def test_the_check_names_what_makes_a_run_not_a_round_1_run(
    tmp_path: Path, meta, commit, why
) -> None:
    d = put(tmp_path, "ppam-b1-glm", [], meta)
    ok, lines = phaseb.check_record(d, commit, TREE)
    assert not ok and any(why in line for line in lines), lines


def test_the_check_fails_without_a_run_json(tmp_path: Path) -> None:
    (tmp_path / "ppam-b1-glm").mkdir()
    ok, lines = phaseb.check_record(tmp_path / "ppam-b1-glm", ROUND)
    assert not ok and "no readable run.json" in lines[0]
    run_dir = str(tmp_path / "ppam-b1-glm")
    assert phaseb.main(["check", "--run-dir", run_dir, "--commit", ROUND]) == 1
    put(tmp_path, "ppam-b1-gemma", [], passes(ROUND))
    good = str(tmp_path / "ppam-b1-gemma")
    assert phaseb.main(["check", "--run-dir", good, "--commit", ROUND, "--tree", TREE]) == 0
    assert phaseb.main(["check", "--run-dir", good, "--tree", "1" * 40]) == 1


def test_a_partial_b1_arm_marks_its_differences_and_a_missing_one_has_none(tmp_path: Path) -> None:
    put(tmp_path, "ppam-snapshot-glm", [rec("glm", "PP-D2", i, "FAIL", SNAP) for i in range(4)])
    put(tmp_path, "ppam-master-glm", [rec("glm", "PP-D2", i, "PASS", MAST) for i in range(4)])
    put(tmp_path, "ppam-b1-glm", [rec("glm", "PP-D2", 0, "PASS", None)], passes(ROUND))
    out = phaseb.build(tmp_path, ["glm"], {})
    assert cells(out, "| b1 - master |")[6:] == ["-3*"] * 4 + ["0*", "0*"]
    assert cells(out, "| b1 - snapshot |")[6:] == ["+1*"] * 4 + ["0*", "0*"]
    assert cells(out, "| PP-D2 ")[4:] == ["+1*", "-3*"]
    assert "`*`: the two arms have different numbers of trials" in out
    # full arms: no mark
    full = tmp_path / "full"
    put(full, "ppam-snapshot-glm", [rec("glm", "PP-D2", i, "FAIL", SNAP) for i in range(2)])
    put(
        full, "ppam-b1-glm", [rec("glm", "PP-D2", i, "PASS", None) for i in range(2)], passes(ROUND)
    )
    assert "*" not in phaseb.build(full, ["glm"], {}).replace("`*`", "")


def test_a_superseding_rerun_directory_is_flagged_as_not_read(tmp_path: Path) -> None:
    """Phase A's lost-session trials were superseded by runs of their own (design/21): the arm is
    as stored, and says so; another config's re-run is not its business."""
    put(tmp_path, "ppam-master-glm", [rec("glm", "PP-D4", 3, "FAIL", MAST)])
    put(tmp_path, "ppam-master-glm-d4rerun", [rec("glm", "PP-D4", 0, "PASS", MAST)])
    put(tmp_path, "ppam-master-deepseek-a5rerun", [rec("deepseek", "PP-A5", 0, "PASS", MAST)])
    out = phaseb.build(tmp_path, ["glm"], {})
    assert "ppam-master-glm-d4rerun holds a re-run that supersedes a stored trial" in out
    assert "deepseek-a5rerun" not in out
    arms = phaseb.collect(tmp_path, "glm", {})
    assert arms["master"].total() == 1  # as stored
